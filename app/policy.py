"""Hybrid retrieval on a local, vetted synthetic policy table."""

import csv
import json
import math
import re
from pathlib import Path

WIDTH = 192
CITIES = {"澄湾": (1, 2), "岚屿": (2,)}
DANGEROUS_CONTENT = r"保证收入|保底|稳赚|一律不招|身份证|银行卡|人脸|手机号|[0-9]{6}"


def ngrams(text):
    return {
        segment[i : i + 2]
        for segment in re.findall(r"[\u4e00-\u9fff]+", text)
        for i in range(len(segment) - 1)
    }


def vocabulary():
    # Assign one coordinate per known bigram. Unseen pairs do not vote for a topic.
    pairs = set()
    with Path("data/policy.csv").open(encoding="utf-8", newline="") as f:
        for row in csv.DictReader(f):
            pairs.update(ngrams(row["question"] + "、" + row["keywords"]))
    if len(pairs) >= WIDTH:
        raise ValueError(
            "Expand the vector column and width before adding more policy terms"
        )
    return {pair: i for i, pair in enumerate(sorted(pairs))}


VOCAB = vocabulary()


def encode(text):
    v = [0] * WIDTH
    for pair in ngrams(text):
        if pair in VOCAB:
            v[VOCAB[pair]] = 1
    if not any(v):
        v[-1] = 1
    norm = math.sqrt(sum(x * x for x in v))
    return json.dumps([round(x / norm, 6) for x in v])


async def seed(conn):
    await conn.execute("""
    CREATE EXTENSION IF NOT EXISTS vector;
    CREATE TABLE IF NOT EXISTS guide(
      city text,version int,source text,topic text,question text,
      keywords text[],answer text,features vector(192) not null,
      primary key(city,version,topic)
    );""")
    async with conn.transaction():
        await conn.execute("delete from guide")
        with Path("data/policy.csv").open(encoding="utf-8", newline="") as f:  # noqa: ASYNC230 - boot only
            for row in csv.DictReader(f):
                city, version = row["city"], int(row["version"])
                keys = row["keywords"].split("|")
                if (
                    version not in CITIES[city]
                    or min(map(len, keys)) < 2
                    or re.search(DANGEROUS_CONTENT, row["answer"])
                ):
                    raise ValueError("Check synthetic policy table before importing")
                await conn.execute(
                    "insert into guide values($1,$2,$3,$4,$5,$6,$7,$8::vector)",
                    city,
                    version,
                    row["source"],
                    row["key"],
                    row["question"],
                    keys,
                    row["answer"],
                    encode(row["question"] + "、" + row["keywords"]),
                )


# Recall by vector and by exact phrases. Abstain if there isn't an explicit topic anchor.
async def search(conn, city, version, query):
    if re.search(
        r"费用|要钱|收费|押金|赔|罚款|多少钱|保修|保险|补贴|工资|押款|退费|时薪|是否免费|电池|价格|地址|发票|资格|必须|强制|考[核试]|通过率|宠物|社保|食宿|住宿|福利|开票|补助|请假|收钱|谁出|多远|罚金|尺码|尺寸|多大|免费|可退|要不要钱|要交钱|报到时间",
        query,
    ):
        return None
    rows = await conn.fetch(
        """
    WITH ranked AS (
        SELECT topic,answer,source,version,
          1-(features <=> $3::vector) AS sim,
          (SELECT count(*) FROM unnest(keywords) term WHERE position(term in $4)>0) AS hits
        FROM guide WHERE city=$1 AND version=$2
    )
    SELECT *,0.30*sim+0.70*least(hits,2) AS score
    FROM ranked WHERE hits>0 ORDER BY score DESC,topic LIMIT 2
    """,
        city,
        version,
        encode(query),
        query,
    )
    if len(rows) != 1 or rows[0]["score"] < 0.715 or rows[0]["sim"] < 0.05:
        return None
    row = rows[0]
    return {
        "topic": row["topic"],
        "source": row["source"],
        "version": row["version"],
        "city": city,
        "answer": row["answer"],
        "similarity": round(row["sim"], 4),
        "score": round(row["score"], 4),
    }
