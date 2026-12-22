import React, { useState, useEffect, useRef } from "react";
import { createRoot } from "react-dom/client";
import "./style.css";

const newKey = () => {
  const b = crypto.getRandomValues(new Uint8Array(16));
  b[6] = (b[6] & 15) | 64;
  b[8] = (b[8] & 63) | 128;
  return [...b]
    .map(
      (x, i) =>
        ([4, 6, 8, 10].includes(i) ? "-" : "") +
        x.toString(16).padStart(2, "0"),
    )
    .join("");
};
const root = "/api/v1/agent/sessions";
const storageKey = "sg:sample-v1",
  pendingKey = "sg:resend-v1";
const askOptions = () => request("/api/v1/options");
const read = (k) => {
  try {
    return JSON.parse(sessionStorage.getItem(k));
  } catch {
    return null;
  }
};
const save = (k, d) =>
  d
    ? sessionStorage.setItem(k, JSON.stringify(d))
    : sessionStorage.removeItem(k);
const after = (ms) => new Promise((ok) => setTimeout(ok, ms));
async function request(endpoint, method = "GET", data, auth, change) {
  const h = { Accept: "application/json" };
  if (auth) h.Authorization = "Bearer " + auth.session_token;
  if (data) h["Content-Type"] = "application/json";
  if (change) {
    h["If-Match"] = String(change.version);
    h["Idempotency-Key"] = change.key;
  }
  const abort = new AbortController(),
    clock = setTimeout(() => abort.abort(), 6500);
  try {
    const response = await fetch(endpoint, {
      method,
      headers: h,
      signal: abort.signal,
      body: data ? JSON.stringify(data) : undefined,
      cache: "no-store",
    });
    const obj = await response.json();
    if (!response.ok)
      throw Object.assign(new Error(obj.message), {
        status: response.status,
        code: obj.code,
      });
    return obj;
  } finally {
    clearTimeout(clock);
  }
}
const glyphs = {
  back: "M15 5l-7 7 7 7",
  next: "M9 5l7 7-7 7",
  check: "M5 13l5 5L20 6",
  arrow: "M4 12h16m-6-6l6 6-6 6",
  phone: "M5 4l4-1 2 5-2 2q2 4 6 6l2-2 5 2-1 4q-1 2-6 0Q5 16 4 7q-1-2 1-3Z",
  help: "M4 14v-3a8 8 0 0116 0v5q0 5-7 5M4 11h3v6H5q-2 0-2-2v-2ZM20 11h-3v6h3v-6ZM10 21h3",
  doc: "M6 3h8l4 4v14H6ZM14 3v5h4M9 12h6m-6 4h4",
  shield: "M12 3L4 6v6q1 6 8 9 7-3 8-9V6ZM8 12l3 3 5-6",
  clock: "M12 3a9 9 0 100 18 9 9 0 000-18ZM12 7v5l3 2",
  info: "M12 3a9 9 0 100 18 9 9 0 000-18ZM12 11v6m0-10v.5",
  pin: "M4 10a8 8 0 0116 0q0 5-8 12-8-7-8-12ZM9 10a3 3 0 106 0 3 3 0 00-6 0Z",
  user: "M8 7a4 4 0 108 0 4 4 0 00-8 0ZM5 20v-1a7 6 0 0114 0v1",
  sound: "M9 6a3 3 0 016 0v5a3 3 0 01-6 0ZM5 10a7 7 0 0014 0M12 17v4m-4 0h8",
  down: "M12 3v12l-5-5m5 5 5-5M4 16v4h16v-4",
  calendar: "M4 6h16v15H4Zm0 5h16M8 4v4m8-4v4m-8 7h2m4 0h2",
  lighthouse:
    "M7 21l2-11h6l2 11M5 21h14M7 10h10M9 10V5h6v5M7 5l5-3 5 3M3 6l2 1m16-1-2 1M9 16l6-2",
};
function I({ name }) {
  return (
    <svg
      className="ico"
      viewBox="0 0 24 24"
      stroke="currentColor"
      strokeWidth="1.8"
      fill="none"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
    >
      <path d={glyphs[name]} />
    </svg>
  );
}
function Bay() {
  return (
    <svg className="bay" viewBox="0 0 184 160" fill="none" aria-hidden="true">
      <circle cx="117" cy="87" r="63" fill="#ffca70" />
      <path
        d="M31 71h61M7 88h62m63-35h41"
        stroke="#fff"
        strokeWidth="7"
        strokeLinecap="round"
      />
      <path d="M4 151Q46 74 101 111Q138 132 192 69v104H2Z" fill="#87CCBB" />
      <path d="M30 155l44-35 25-3 18-27 26 26 42-1v49H30Z" fill="#347969" />
      <g transform="rotate(4 106 85)">
        <path d="M82 127l10-69h24l10 69Z" fill="#FFFCF5" />
        <path
          d="M88 85l30-13 2 16-35 16ZM84 118l38-17 2 15-24 12H82Z"
          fill="#FF6943"
        />
        <rect x="86" y="52" width="36" height="10" rx="3" fill="#103C44" />
        <rect x="92" y="35" width="24" height="20" fill="#fff" />
        <path d="M90 35h28l-14-11Z" fill="#F96437" />
        <path
          d="M93 36v15m11-15v15m11-15v15m-27 3V44m31 10V44M104 24v-7"
          stroke="#143c43"
          strokeWidth="3"
        />
        <rect x="98" y="65" width="5.8" height="10" rx="2.9" fill="#153e43" />
      </g>
      <path d="M13 158q44-24 76-30 35-8 58 3l44-6v43H18Z" fill="#0C514E" />
      <path d="M80 160q15-16 51-16t56-10v35" fill="#43BDA7" />
      <path
        d="M48 41q9-1 12 6 3-9 11-9M41 52q5-1 8 4 1-6 7-7"
        stroke="#286465"
        strokeWidth="2.5"
        strokeLinecap="round"
      />
    </svg>
  );
}
function Act({
  children,
  icon,
  onClick,
  kind = "",
  disabled = false,
  ...rest
}) {
  return (
    <button
      className={"act " + kind}
      type="button"
      disabled={disabled}
      onClick={onClick}
      {...rest}
    >
      {icon && <I name={icon} />}
      {children}
    </button>
  );
}
function Entry({ ok, setOK, go, begin, busy, ready, online, retry }) {
  return (
    <div className="body stack intro">
      <div className="hero">
        <div className="hero-text">
          <div className="mark">泊岸 · 体验站</div>
          <h1>
            到站面试
            <br />
            先约时间
          </h1>
          <span>填 7 项，选时段</span>
        </div>
        <Bay />
      </div>
      <section className="sheet">
        <h2>开始前，请先了解</h2>
        {[
          [
            "doc",
            "只用模拟资料",
            "出生年月、意向街道、工作方式、交通工具、到岗时间、配送经验、健康证状态和入口渠道。",
          ],
          [
            "shield",
            "仅演示登记与预约",
            "不收真实姓名、电话、证件或定位。所有站点均为虚构，不产生真实面试。",
          ],
          [
            "clock",
            "24 小时后失效",
            "服务端到期清理。可随时查看、更正、下载副本，或撤回授权并删除。",
          ],
        ].map(([icon, label, p]) => (
          <div className="fact" key={icon}>
            <I name={icon} />
            <div>
              <strong>{label}</strong>
              <p>{p}</p>
            </div>
          </div>
        ))}
      </section>
      <label className="consent">
        <input
          type="checkbox"
          checked={ok}
          onChange={(e) => setOK(e.target.checked)}
        />
        <span>我已阅读并同意按此说明使用模拟资料</span>
      </label>
      {ready ? (
        <Act kind="primary" onClick={begin} disabled={!ok || busy || !online}>
          开始模拟报名 <I name="arrow" />
        </Act>
      ) : (
        <Act onClick={retry}>重新连接演示站</Act>
      )}
      <Act kind="plain" onClick={() => go("decline")} disabled={busy}>
        不同意，改用电话咨询
      </Act>
    </div>
  );
}
const displaySlot = (s) =>
  Number(s.slice(5, 7)) +
  " 月 " +
  Number(s.slice(8, 10)) +
  " 日 " +
  s.slice(11, 16);
function ChipList({ options, onClick, disabled, chosen }) {
  return (
    <div className="chips">
      {options.map((q) => (
        <Act
          key={q}
          disabled={disabled}
          kind={chosen === q ? "chosen" : "chip"}
          onClick={() => onClick(q)}
        >
          {q}
        </Act>
      ))}
    </div>
  );
}
// The packaged demo disables both microphone access and the native bridge.
// The text supplied by an optional on-device adapter must still pass the same allow-list.
async function readLocalSpeech(adapter = null) {
  if (!adapter || adapter.localOnly !== true)
    throw new Error("No local adapter");
  return adapter.transcribeOnce({ language: "zh-CN", record: false });
}
function Talk({ snap, ops, go, send, blocked, wait }) {
  const [msg, setMsg] = useState(""),
    [tip, setTip] = useState(""),
    [more, setMore] = useState(false);
  const t = snap.progress,
    end = snap.actions.includes("end_minor"),
    textInput = useRef(null),
    opts = [...snap.quick_replies, ...ops.policy];
  const submit = (text) => {
    if (!opts.includes(text.trim())) {
      setTip("仅演示所列短语，不要输入个人信息。");
      return;
    }
    setMsg("");
    setTip("");
    offerClip(false);
    send("/messages", { text: text.trim() }, "talk");
  };
  const log = snap.history;
  const [voiceDemo, offerClip] = useState(false);
  const voice = async () => {
    // Only a reviewed, local speech adapter can be wired in. Never use a cloud recognizer as a fallback.
    try {
      const raw = await readLocalSpeech();
      const transcript = raw.trim();
      if (!opts.includes(transcript)) throw new Error("Outside catalogue");
      setMsg(transcript);
      setTip("请核对识别结果，再点发送。");
    } catch {
      offerClip(true);
      setTip("模拟语音服务暂不可用，请选短语或输入文字。未开启麦克风。");
    }
    textInput.current?.focus();
  };
  return (
    <div className="body stack">
      <div className="sheet progress">
        <div className="row">
          <strong>报名进度</strong>
          <b data-testid="progress">
            {t.done} / {t.total}
          </b>
        </div>
        <div className="bar" aria-label={"已完成 " + t.done + " 项"}>
          {Array.from({ length: 7 }, (_, i) => (
            <span key={i} className={i < t.done ? "filled" : ""} />
          ))}
        </div>
        {t.done > 0 ? (
          <div className="fields">
            {t.fields.map((k) => (
              <span key={k.field}>{k.label}</span>
            ))}
          </div>
        ) : (
          <small>仅用模拟选项，请勿输入个人信息</small>
        )}
      </div>
      {!end && log.length > 2 && (
        <Act kind="quiet" onClick={() => setMore(!more)}>
          {more ? "收起历史记录" : "查看前面的对话"}
        </Act>
      )}
      <div className="messages" aria-live="polite">
        {(more ? log : log.slice(-2)).map((r, i) => (
          <React.Fragment key={i}>
            {r.question && <div className="bot">{r.question}</div>}
            <div className="self">{r.answer}</div>
            {r.kind === "policy" && (
              <div className="bot source">
                <strong>常见问题</strong>
                <p>{r.body}</p>
                <b>{r.source}</b>
                <small>仅作演示，以现场确认为准。</small>
              </div>
            )}
          </React.Fragment>
        ))}
        <div className="bot active">
          <span className="agentMark">
            <I name="lighthouse" />
            小泊 · AI 助手
          </span>
          {snap.reply}
        </div>
      </div>
      {!end && (
        <>
          {t.done === 7 ? (
            <Act
              kind="primary"
              icon="pin"
              disabled={blocked}
              onClick={() => go(snap.booking ? "ticket" : "stations")}
            >
              {snap.booking ? "查看我的预约" : "选择站点和时段"}
            </Act>
          ) : (
            <ChipList
              options={snap.quick_replies}
              disabled={blocked}
              onClick={submit}
            />
          )}
          {wait && (
            <div className="pending" role="status">
              已保留这次选择，联网后继续。
            </div>
          )}
          <section className="policy">
            <h3>面试常见问题</h3>
            <ChipList
              options={ops.policy}
              onClick={submit}
              disabled={blocked}
            />
          </section>
          <form
            onSubmit={(e) => {
              e.preventDefault();
              submit(msg);
            }}
          >
            <div className="inputrow">
              <Act
                kind="plain round"
                disabled={blocked}
                icon="sound"
                aria-label="语音输入"
                onClick={voice}
              />
              <input
                ref={textInput}
                type="text"
                maxLength="48"
                autoComplete="off"
                value={msg}
                aria-label="演示短语"
                placeholder="输入上方短语"
                onChange={(e) => setMsg(e.target.value)}
              />
              <button className="send" disabled={blocked || !msg.trim()}>
                发送
              </button>
            </div>
            {tip && <p role="status">{tip}</p>}
            {voiceDemo && (
              <Act
                kind="quiet"
                disabled={blocked}
                onClick={async () => {
                  const demo = {
                    localOnly: true,
                    transcribeOnce: async () => opts[0],
                  };
                  const result = await readLocalSpeech(demo);
                  if (opts.includes(result)) setMsg(result);
                  setTip("已填入模拟转写，请核对后点发送。");
                  offerClip(false);
                  textInput.current?.focus();
                }}
              >
                试填模拟转写
              </Act>
            )}
          </form>
        </>
      )}
      <Act kind="plain" icon="user" onClick={() => go("profile")}>
        我的资料
      </Act>
    </div>
  );
}
function Stations({ snap, go, send, blocked }) {
  const [pick, select] = useState(null);
  const old = snap.booking;
  return (
    <div className="body stack">
      <h1>{old ? "更换预约" : "选择面试站点"}</h1>
      <p>
        {old
          ? "确认新时段前，原预约继续有效。"
          : "按模拟距离排序，时间均为北京时间。"}
      </p>
      {snap.stations.map((s, i) => (
        <section className="sheet place" key={s.id}>
          <div className="row">
            <h2>{s.name}</h2>
            <b>{s.distance_km} km</b>
          </div>
          <p>
            <I name="pin" />
            {s.arrival} · 在招 {s.open_quota} 人
          </p>
          <div className="chips slots">
            {s.slots.map((k) => {
              const marked = pick?.s === s && pick?.k === k,
                prev = old?.station_id === s.id && old?.slot_start === k;
              return (
                <Act
                  key={k}
                  aria-pressed={marked}
                  disabled={blocked || prev}
                  kind={marked ? "chosen" : "chip"}
                  onClick={() => select({ s, k })}
                >
                  {displaySlot(k)}
                  {prev ? " · 原预约" : ""}
                </Act>
              );
            })}
          </div>
        </section>
      ))}
      <div className="bottom stack">
        {pick ? (
          <strong>
            {pick.s.name} · {displaySlot(pick.k)}
          </strong>
        ) : (
          <small>请选择一个可用时段</small>
        )}
        <Act
          disabled={blocked || !pick}
          onClick={() =>
            send(
              "/bookings",
              {
                station_id: pick.s.id,
                slot_start: pick.k,
                replace_id: old?.id || null,
              },
              "ticket",
            )
          }
          kind="primary"
        >
          {old ? "确认改约" : "确认预约"}
        </Act>
      </div>
    </div>
  );
}
function Ticket({ snap, go, send, blocked }) {
  const b = snap.booking,
    st = snap.stations.find((s) => s.id === b.station_id);
  return (
    <div className="body stack">
      <section className="ticket sheet">
        <div className="seal">
          <I name="check" />
        </div>
        <strong>模拟预约已确认</strong>
        <h1>{st.name}</h1>
        <h2>{displaySlot(b.slot_start)}</h2>
        <small>北京时间 · 仅演示</small>
        <div className="stub">
          <span>预约号</span>
          <strong>{b.id.slice(0, 8).toUpperCase()}</strong>
        </div>
      </section>
      <section className="sheet">
        <h2>到站须知</h2>
        <p>在{st.arrival}出示预约号。请勿发送证件或支付任何费用。</p>
        <p>演示须知 · 到站 01</p>
        <div className="chips">
          <Act kind="chip" icon="pin" onClick={() => go("route")}>
            站点导航
          </Act>
          <Act kind="chip" icon="phone" onClick={() => go("call")}>
            拨打站长虚拟号
          </Act>
        </div>
      </section>
      <Act kind="primary" disabled={blocked} onClick={() => go("stations")}>
        更改时段或站点
      </Act>
      <div className="row">
        <Act onClick={() => go("profile")} kind="quiet" icon="user">
          我的资料
        </Act>
        <Act kind="quiet" disabled={blocked} onClick={() => go("cancel")}>
          取消预约
        </Act>
      </div>
    </div>
  );
}
function Profile({ snap, ops, send, go, copy, blocked }) {
  const [field, edit] = useState(null);
  return (
    <div className="body stack">
      <h1>我的资料</h1>
      <section className="sheet">
        <h2>报名资料</h2>
        {snap.progress.fields.map((a) => (
          <React.Fragment key={a.field}>
            <div className="line">
              <small>{a.label}</small>
              <strong>{a.value}</strong>
              <Act
                disabled={blocked}
                kind="quiet"
                aria-label={"更正" + a.label}
                onClick={() => edit(field === a.field ? null : a.field)}
              >
                {field === a.field ? "收起" : "更正"}
              </Act>
            </div>
            {a.field === field && (
              <ChipList
                options={ops.choices[field]}
                disabled={blocked}
                chosen={a.value}
                onClick={(value) => {
                  edit(null);
                  send("/profile", { field, value }, "profile", "PATCH");
                }}
              />
            )}
          </React.Fragment>
        ))}
        {!snap.progress.done && <p>尚无已填写项目。</p>}
        <p>同意版本 {snap.candidate.consent_version}</p>
        <p>记录于 {displaySlot(snap.candidate.consent_at)}，24 小时后失效。</p>
      </section>
      <Act kind="primary" icon="down" disabled={blocked} onClick={copy}>
        下载资料副本
      </Act>
      <Act kind="soft" icon="help" onClick={() => go("help")}>
        联系人工
      </Act>
      <Act kind="plain danger" onClick={() => go("erase")} disabled={blocked}>
        撤回授权并删除
      </Act>
    </div>
  );
}
function App() {
  const [ops, setOps] = useState(null),
    [auth, setAuth] = useState(() => read(storageKey)),
    [job, setJob] = useState(() => read(pendingKey)),
    [snap, show] = useState(null),
    [screen, setScreen] = useState(auth ? "resume" : "entry"),
    [busy, lock] = useState(false),
    [online, net] = useState(navigator.onLine),
    [ok, check] = useState(false),
    [error, warn] = useState(""),
    [info, hint] = useState(""),
    [again, tryAgain] = useState(0);
  const last = useRef("entry"),
    running = useRef(false),
    current = useRef(screen),
    top = useRef(null);
  const home = (d) => (d?.booking ? "ticket" : d ? "talk" : "entry");
  const uri = (a) => root + "/" + a.session_id;
  const loadOptions = () =>
    askOptions()
      .then(setOps)
      .catch(() => warn("暂时无法加载，请检查连接后重试。"));
  const jump = (next) => {
    current.current = next;
    setScreen(next);
    hint("");
    warn("");
    window.scrollTo({ top: 0, behavior: "instant" });
  };
  const go = (next) => {
    if (next === "help") last.current = screen;
    jump(next);
  };
  const eraseLocal = (target = "entry") => {
    save(pendingKey, null);
    save(storageKey, null);
    setAuth(null);
    setJob(null);
    show(null);
    check(false);
    jump(target);
  };
  const issue = (e) => {
    if (e.status === 401) {
      eraseLocal();
      warn("会话已失效，请重新开始。");
      return;
    }
    warn(e.status ? e.message : "网络暂不可用，请稍后重试。");
  };
  const resume = async (a) => {
    if (!a) return;
    try {
      const fresh = await request(uri(a), "GET", null, a);
      show(fresh);
      jump(home(fresh));
    } catch (e) {
      issue(e);
    }
  };
  useEffect(() => {
    const on = () => net(true),
      off = () => net(false);
    window.addEventListener("online", on);
    window.addEventListener("offline", off);
    return () => {
      window.removeEventListener("online", on);
      window.removeEventListener("offline", off);
    };
  }, []);
  useEffect(() => {
    if (online && !ops) {
      loadOptions();
      return;
    }
    if (online && auth && !snap && screen === "resume") resume(auth);
  }, [online, ops]);
  async function begin() {
    if (!ok || busy || !ops || !online) return;
    lock(true);
    warn("");
    const channel = new URLSearchParams(location.search).get("source_channel");
    try {
      const s = await request(root, "POST", {
        accepted: true,
        consent_version: ops.version,
        consent_at: new Date().toISOString(),
        source_channel: ops.channels.includes(channel) ? channel : "walkin",
      });
      const a = { session_id: s.session_id, session_token: s.session_token };
      save(storageKey, a);
      setAuth(a);
      show(s);
      jump("talk");
    } catch (e) {
      issue(e);
    } finally {
      lock(false);
    }
  }
  function send(path, data, next, method = "POST") {
    if (job || busy || !auth || !snap) return;
    const change = {
      path,
      data,
      next,
      method,
      version: snap.revision,
      key: newKey(),
      sid: auth.session_id,
    };
    save(pendingKey, change);
    setJob(change);
  }
  useEffect(() => {
    if (!job || !online || !auth || !snap || running.current) return;
    if (job.sid !== auth.session_id) {
      save(pendingKey, null);
      setJob(null);
      return;
    }
    running.current = true;
    lock(true);
    warn("");
    const fresh = () =>
      request(uri(auth) + job.path, job.method, job.data, auth, job);
    const clear = () => {
      setJob(null);
      save(pendingKey, null);
    };
    fresh()
      .then((d) => {
        clear();
        show(d);
        if (job.path === "/handoff") {
          jump("handed");
          return;
        }
        jump(d.actions.includes("end_minor") ? "talk" : job.next);
        if (job.path === "/profile") hint("已更正模拟资料。");
        if (job.path === "/cancel") hint("预约已取消，报名进度保留。");
        if (job.path === "/messages")
          setTimeout(
            () =>
              document
                .querySelector(".bot.active")
                ?.scrollIntoView({ block: "center" }),
            70,
          );
      })
      .catch(async (e) => {
        if (!e.status || e.status >= 500) {
          warn("连接中断，当前操作已保留。");
          await after(1250);
          tryAgain((i) => i + 1);
        } else {
          clear();
          if (e.status === 409) await resume(auth);
          issue(e);
        }
      })
      .finally(() => {
        running.current = false;
        lock(false);
      });
  }, [job, online, auth, snap, again]);
  async function withdraw() {
    if (busy || !auth || job) return;
    lock(true);
    warn("");
    try {
      await request(uri(auth), "DELETE", { confirm: true }, auth);
      eraseLocal("erased");
    } catch (e) {
      issue(e);
    } finally {
      lock(false);
    }
  }
  async function copy() {
    if (busy || !auth) return;
    lock(true);
    warn("");
    try {
      const c = await request(uri(auth) + "/copy", "GET", null, auth);
      const a = document.createElement("a");
      a.href = URL.createObjectURL(
        new Blob([JSON.stringify(c, null, 2)], { type: "application/json" }),
      );
      a.download = "seaglass-sample.json";
      document.body.appendChild(a);
      a.click();
      a.remove();
      setTimeout(() => URL.revokeObjectURL(a.href), 2800);
      hint("已生成模拟资料副本。");
    } catch (e) {
      issue(e);
    } finally {
      lock(false);
    }
  }
  const blocked = busy || !!job;
  function back() {
    const target =
      {
        decline: "entry",
        help: last.current,
        handed: last.current,
        call: "ticket",
        route: "ticket",
        erase: "profile",
        cancel: "ticket",
        stations: home(snap),
        profile: home(snap),
        erased: "entry",
        ticket: "talk",
      }[screen] || home(snap);
    jump(target);
  }
  function infoPage(
    icon,
    title,
    body,
    label,
    action,
    alt = true,
    alert = false,
  ) {
    return (
      <div className="body stack">
        <section className="sheet note">
          <div className={"seal " + (alert ? "red" : "")}>
            <I name={icon} />
          </div>
          <h1>{title}</h1>
          <p>{body}</p>
        </section>
        {action && (
          <Act
            kind={alert ? "primary alert" : "primary"}
            disabled={blocked || !online}
            onClick={action}
          >
            {label}
          </Act>
        )}
        {alt && (
          <Act kind="soft" onClick={back}>
            返回
          </Act>
        )}
      </div>
    );
  }
  function pane() {
    if (screen === "entry")
      return (
        <Entry
          ok={ok}
          setOK={check}
          go={go}
          begin={begin}
          busy={busy}
          ready={!!ops}
          retry={loadOptions}
          online={online}
        />
      );
    if (screen === "decline")
      return infoPage(
        "phone",
        "电话咨询",
        "你没有同意报名，系统没有创建档案。可通过线下电话了解详情。",
        "查看电话演示",
        () => go("line"),
      );
    if (screen === "line" || screen === "call")
      return infoPage(
        "phone",
        screen === "call" ? "站长虚拟号" : "电话演示",
        "这是模拟转接。演示环境没有配置真实号码，不会拨出电话。",
        null,
        null,
      );
    if (screen === "help")
      return infoPage(
        "help",
        "联系人工",
        "模拟人工台会收到你的请求。这里没有真人接听，不会影响任何实际报名。",
        auth ? "发起模拟转接" : "查看电话演示",
        () => (auth ? send("/handoff", {}, "handed") : go("line")),
      );
    if (screen === "handed")
      return infoPage(
        "check",
        "已发起模拟转接",
        "会话记录中已保存这次请求。你可以返回继续体验。",
        null,
        null,
      );
    if (screen === "erased")
      return infoPage(
        "check",
        "授权已撤回",
        "模拟档案、预约和当前会话均已删除。此前自行下载的文件需要单独处理。",
        "回到首页",
        () => go("entry"),
        false,
      );
    if (!snap || !ops || screen === "resume")
      return infoPage(
        "clock",
        "正在恢复进度",
        "重连后将读取最新状态。",
        "重新读取",
        () => {
          loadOptions();
          resume(auth);
        },
        false,
      );
    if (screen === "talk")
      return <Talk {...{ snap, ops, go, send, blocked, wait: !!job }} />;
    if (screen === "stations")
      return <Stations {...{ snap, go, send, blocked }} />;
    if (screen === "ticket" && snap.booking)
      return <Ticket {...{ snap, go, send, blocked }} />;
    if (screen === "profile")
      return <Profile {...{ snap, ops, send, go, copy, blocked }} />;
    if (screen === "erase")
      return infoPage(
        "shield",
        "撤回并删除资料？",
        "删除后将取消模拟预约并清除全部报名资料，无法恢复。",
        "确认撤回并删除",
        withdraw,
        true,
        true,
      );
    if (screen === "cancel")
      return infoPage(
        "calendar",
        "取消这次预约？",
        "当前模拟时段将释放，登记的七项资料仍可使用。",
        "确认取消预约",
        () => send("/cancel", { booking_id: snap.booking.id }, "talk"),
        true,
        true,
      );
    if (screen === "route" && snap.booking) {
      const st = snap.stations.find((s) => s.id === snap.booking.station_id);
      return infoPage(
        "pin",
        st.name + " · 导航",
        "从站点入口步行前往" +
          st.arrival +
          "，向工作人员出示预约号。站点为虚构，未获取你的定位。",
        null,
        null,
      );
    }
    return null;
  }
  return (
    <main ref={top} data-screen={screen}>
      <header>
        <div className="top">
          <div className="row">
            {!["talk", "entry", "resume", "erased"].includes(screen) && (
              <Act
                kind="plain round"
                icon="back"
                aria-label="返回上一页"
                onClick={back}
              />
            )}
            <div className="logo">
              <I name="lighthouse" />
              泊岸
            </div>
            <Act
              kind="soft help"
              icon="help"
              disabled={
                screen === "help" ||
                screen === "handed" ||
                screen === "resume" ||
                !!job
              }
              onClick={() => go("help")}
            >
              转人工
            </Act>
          </div>
          <div className="notice">
            <i />
            本服务由 AI 提供 · 可随时转人工
          </div>
          {(!online || error || info || (job && !busy)) && (
            <div
              className={"hint " + (online && !error && !job ? "good" : "")}
              role="status"
            >
              {!online
                ? "网络已断开，恢复后会自动续接。"
                : error || info || "正在同步…"}
            </div>
          )}
        </div>
      </header>
      {pane()}
    </main>
  );
}
createRoot(document.getElementById("root")).render(<App />);
