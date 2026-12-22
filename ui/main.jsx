import React, { useEffect, useState } from "react";
import { createRoot } from "react-dom/client";
import {
  ConfigProvider,
  App,
  Button,
  Select,
  Input,
  InputNumber,
  Switch,
  Tag,
  Table,
  Tabs,
  Alert,
  Spin,
  Drawer,
} from "antd";
import "./style.css";

const roles = {
  maker: "配置编辑",
  checker: "独立复核",
  lead: "运营管理",
  reader: "只读访客",
};
const roleLabels = {
  editor: "编辑",
  reviewer: "复核",
  admin: "管理员",
  viewer: "访客",
};
const labels = {
  birth_ym: "出生年月",
  area_text: "所在区域",
  job_type: "工作类型",
  has_ebike: "自有电动车",
  start_text: "到岗时间",
  experience_text: "从业经验",
  health_cert: "健康证状态",
};
const steps = {
  consent: "获得授权",
  age_check: "年龄检查",
  end_minor: "未成年终止分支",
  collect: "信息采集",
  answer: "政策答疑",
  book: "面试预约",
  handoff: "转人工",
};
const n = (x) => Number(x).toLocaleString("zh-CN");
const pct = (a, b) => (b ? ((100 * a) / b).toFixed(1) + "%" : "—");
const opt = (a) => a.map((value) => ({ value, label: value }));
const defaultFilters = { start_date: "2026-10-01", end_date: "2026-10-28" };
async function api(path, session, data, raw = false) {
  const headers = { "Content-Type": "application/json" };
  if (session) headers.Authorization = "Bearer " + session.access_token;
  const r = await fetch("/api/v1/" + path, {
    method: data ? "POST" : "GET",
    body: data ? JSON.stringify(data) : undefined,
    headers,
  });
  if (!r.ok) throw Error((await r.json()).message);
  return raw ? r.blob() : r.json();
}
function save(data, filename) {
  const url = URL.createObjectURL(data),
    a = document.createElement("a");
  a.href = url;
  a.download = filename;
  a.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}
const paths = {
  grid: "M4 4h6v6H4z M14 4h6v6h-6z M4 14h6v6H4z M14 14h6v6h-6z",
  swap: "M3 7H21M3 17H21M7 4v6M16 14v6",
  clock: "M20 12a8 8 0 1 1-16 0 8 8 0 1 1 16 0 M12 7v6l4 2",
  export: "M12 3v12m-5-5 5 5 5-5M4 15v5h16v-5",
  tip: "M20 12a8 8 0 1 1-16 0 8 8 0 1 1 16 0 M12 11v5M12 7v1",
  close: "M5 5l14 14M5 19 19 5",
  return: "M20 13a8 8 0 1 1-3-7l2 3m0-6v6h-6",
};
function Icon({ name, size = 17 }) {
  return (
    <svg
      aria-hidden="true"
      width={size}
      height={size}
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeLinecap="round"
      strokeLinejoin="round"
      strokeWidth="1.8"
    >
      <path d={paths[name]} />
    </svg>
  );
}
function Header({ tab, session, setTab, login }) {
  return (
    <header>
      <div className="top">
        <div className="brand">
          <svg width="30" height="30" viewBox="0 0 32 32">
            <rect x="1" y="1" width="30" height="30" rx="9" fill="#9af1ac" />
            <path d="M7 20L12 8h6l-5 12zM15 24l5-12h5l-5 12z" fill="#112d36" />
          </svg>
          泊岸 <span>PIER</span>
        </div>
        <nav>
          {[
            ["metrics", "grid", "运营概览"],
            ["config", "swap", "配置与发布"],
            ["audit", "clock", "操作记录"],
          ].map(([key, icon, t]) => (
            <button
              className={tab === key ? "chosen" : ""}
              key={key}
              onClick={() => setTab(key)}
              disabled={key !== "metrics" && session?.role === "viewer"}
            >
              <Icon name={icon} />
              {t}
            </button>
          ))}
        </nav>
        <div className="rightbar">
          <span className="sample">合成数据</span>
          <span className="avatar">{roles[session?.actor]?.slice(0, 1)}</span>
          <select
            aria-label="切换演示身份"
            value={session?.actor || "lead"}
            onChange={(e) => login(e.target.value)}
          >
            {Object.keys(roles).map((k) => (
              <option key={k} value={k}>
                {roles[k]}
              </option>
            ))}
          </select>
        </div>
      </div>
    </header>
  );
}
function AreaChart({ data, capacity }) {
  const [focus, setFocus] = useState(-1);
  const ceil = capacity
    ? Math.max(capacity + 4, ...data.map((d) => d.n + 2))
    : Math.ceil(Math.max(1, ...data.map((d) => d.n)) / 100) * 100;
  const x = (i) => 44 + (data.length === 1 ? 0.5 : i / (data.length - 1)) * 656,
    y = (v) => 194 - (v / ceil) * 171;
  const line = (k) =>
    data.map((a, i) => (i ? "L" : "M") + x(i) + " " + y(a[k])).join(" ");
  const idx = focus < 0 ? data.length - 1 : Math.min(focus, data.length - 1);
  const sel = data[idx];
  return (
    <div className="svgChart" onMouseLeave={() => setFocus(-1)}>
      <svg
        viewBox="0 0 720 231"
        role="img"
        aria-label={capacity ? "小时并发峰值与容量线" : "进线和完成报名趋势"}
      >
        <defs>
          <linearGradient
            id={capacity ? "seaB" : "seaA"}
            x1="0"
            y1="0"
            x2="0"
            y2="1"
          >
            <stop offset="0" stopColor="#008778" stopOpacity=".21" />
            <stop offset="1" stopColor="#008778" stopOpacity=".015" />
          </linearGradient>
        </defs>
        {[0, 1, 2, 3, 4].map((i) => (
          <g key={i}>
            <line
              x1="44"
              x2="700"
              y1={y((ceil * i) / 4)}
              y2={y((ceil * i) / 4)}
              stroke="#e3eae8"
              strokeDasharray="4 3"
            />
            <text x="32" textAnchor="end" y={4 + y((ceil * i) / 4)}>
              {+((ceil * i) / 4).toFixed(1)}
            </text>
          </g>
        ))}
        <path
          d={line("n") + " L" + x(data.length - 1) + " 194 L" + x(0) + " 194Z"}
          fill={capacity ? "url(#seaB)" : "url(#seaA)"}
        />
        <path
          d={line("n")}
          fill="none"
          stroke="#008878"
          strokeLinejoin="round"
          strokeWidth="3"
        />
        {capacity ? (
          <line
            x1="44"
            x2="700"
            y1={y(capacity)}
            y2={y(capacity)}
            stroke="#d68824"
            strokeWidth="2"
            strokeDasharray="6 4"
          />
        ) : (
          <path
            d={line("m")}
            fill="none"
            stroke="#757ad7"
            strokeWidth="2.5"
            strokeLinejoin="round"
          />
        )}
        {data.map((a, i) =>
          i % Math.ceil(data.length / 7) === 0 ? (
            <text key={i} x={x(i)} textAnchor="middle" y="218">
              {a.day}
            </text>
          ) : null,
        )}
        {sel && (
          <g>
            <line
              x1={x(idx)}
              x2={x(idx)}
              y1="20"
              y2="194"
              stroke="#a0bdb9"
              strokeDasharray="3 3"
            />
            <circle
              cx={x(idx)}
              cy={y(sel.n)}
              r="5"
              fill="#008878"
              stroke="white"
              strokeWidth="2"
            />
            {!capacity && (
              <circle
                cx={x(idx)}
                cy={y(sel.m)}
                r="4"
                fill="#757ad7"
                stroke="white"
                strokeWidth="2"
              />
            )}
          </g>
        )}
        {data.map((a, i) => (
          <rect
            key={i}
            x={x(i) - 330 / Math.max(1, data.length - 1)}
            y="10"
            width={660 / Math.max(1, data.length - 1)}
            height="185"
            fill="transparent"
            onMouseEnter={() => setFocus(i)}
          />
        ))}
      </svg>
      {focus >= 0 && sel && (
        <div
          className="float"
          style={{ left: Math.min(72, (100 * x(idx)) / 720) + "%" }}
        >
          {sel.day} ·{" "}
          {capacity ? "并发 " + sel.n : "进线 " + sel.n + " / 报名 " + sel.m}
        </div>
      )}
    </div>
  );
}
function Pane({ title, hint, children, className = "" }) {
  return (
    <section className={"pane " + className}>
      <div className="phead">
        <h3>{title}</h3>
        <span className="caption">{hint}</span>
      </div>
      {children}
    </section>
  );
}
function Filter({ value, onChange, opts }) {
  const items = [
    ["city", "全部城市", opts.cities],
    [
      "station",
      "全部站点",
      opts.stations
        .filter((s) => !value.city || s.city === value.city)
        .map((s) => s.station),
    ],
    ["channel", "全部渠道", opts.channels],
  ];
  return (
    <div className="filters">
      <div className="dates">
        {["start_date", "end_date"].map((k, i) => (
          <React.Fragment key={k}>
            {i === 1 && <span>至</span>}
            <input
              aria-label={i ? "结束日期" : "开始日期"}
              type="date"
              value={value[k]}
              onChange={(e) => onChange({ ...value, [k]: e.target.value })}
            />
          </React.Fragment>
        ))}
      </div>
      {items.map(([key, ph, values]) => (
        <Select
          aria-label={ph}
          key={key}
          value={value[key] || ""}
          onChange={(v) =>
            onChange({
              ...value,
              [key]: v,
              ...(key === "city" ? { station: "" } : {}),
            })
          }
          options={[{ label: ph, value: "" }, ...opt(values)]}
        />
      ))}
      <Button
        type="text"
        onClick={() => onChange({ ...defaultFilters })}
        icon={<Icon name="return" />}
      >
        重置
      </Button>
    </div>
  );
}
function Summary({ data }) {
  let k = data.kpi;
  const stats = [
    ["进线总量", n(k.entries), "人", "按首次进线日期归组"],
    [
      "AI 接待率",
      k.ai_rate,
      "%",
      "接待 " + n(data.trend.reduce((a, r) => a + r.ai, 0)) + " 人",
    ],
    ["报名完整率", k.completion_rate, "%", "完成 " + n(data.funnel[1]) + " 人"],
    [
      "平均首响",
      (k.mean_ms / 1000).toFixed(2),
      "秒",
      "P95 为 " + (k.p95_ms / 1000).toFixed(2) + " 秒",
    ],
    ["预约到面率", k.attendance_rate, "%", "已扣除取消预约"],
    ["转人工率", k.handoff_rate, "%", "占全部进线"],
    ["入职人数", n(k.hired), "人", "整体转化 " + pct(k.hired, k.entries)],
  ];
  return (
    <div className="stats">
      {stats.map(([key, v, u, hint]) => (
        <div className="metric" key={key}>
          <div>{key}</div>
          <strong>
            {v}
            <small>{u}</small>
          </strong>
          <span>{hint}</span>
        </div>
      ))}
    </div>
  );
}
function Funnel({ f }) {
  return (
    <Pane title="招聘漏斗" hint="相邻环节转化率">
      <div className="funnel">
        {["进线", "完整报名", "有效预约", "到面", "入职"].map((stage, i) => (
          <div key={i}>
            <span>{stage}</span>
            <b>{n(f[i])}</b>
            <i>
              <em
                style={{
                  width: (100 * f[i]) / (f[0] || 1) + "%",
                  background: [
                    "#087b6e",
                    "#159889",
                    "#39ac95",
                    "#5cc5ac",
                    "#93d9b7",
                  ][i],
                }}
              />
            </i>
            <strong>{i ? pct(f[i], f[i - 1]) : "—"}</strong>
          </div>
        ))}
      </div>
    </Pane>
  );
}
function Channels({ rows }) {
  const cols = [
    ["渠道", "channel"],
    ["进线", "entries"],
    ["完成报名", "completed"],
    ["有效预约", "booked"],
    ["到面", "onsite"],
    ["入职", "hired"],
    ["入职转化", "conversion"],
  ].map(([title, dataIndex], i) => ({
    title,
    dataIndex,
    align: i ? "right" : "left",
    render: (v) =>
      i === 6 ? (
        <strong style={{ color: "#007968" }}>{v}%</strong>
      ) : i ? (
        n(v)
      ) : (
        v
      ),
  }));
  return (
    <Pane title="渠道效果" hint="按进线量排序">
      <Table
        pagination={false}
        size="small"
        rowKey="channel"
        dataSource={rows}
        columns={cols}
        scroll={{ x: 560 }}
        locale={{ emptyText: "无进线" }}
      />
    </Pane>
  );
}
function Quota({ rows }) {
  return (
    <Pane title="站点名额" hint="本期入职 / 名额 · 缺口">
      <div className="quota">
        {rows.map((row) => (
          <div key={row.station}>
            <span>{row.station}</span>
            <i>
              <em style={{ width: Math.min(row.filled_pct, 100) + "%" }} />
            </i>
            <b>
              {n(row.hired)} / {n(row.quota)}
            </b>
            <strong style={{ color: row.gap ? "#b26221" : "#007968" }}>
              {row.gap ? "缺 " + n(row.gap) : "已满"}
            </strong>
          </div>
        ))}
      </div>
    </Pane>
  );
}
function Quality({ qa }) {
  return (
    <Pane title="AI 质检" hint={"违规率 " + pct(qa.violations, qa.sampled)}>
      <div className="qa">
        <div>
          抽检 <b>{n(qa.sampled)}</b>
        </div>
        <div>
          违规 <b>{n(qa.violations)}</b>
        </div>
      </div>
      <div className="gapList">
        <label>常见知识缺口</label>
        {qa.gaps.length ? (
          qa.gaps.map((a, i) => (
            <div key={a.topic}>
              <small>{i + 1}</small>
              <span>{a.topic}</span>
              <i>
                <em style={{ width: pct(a.count, qa.gaps[0].count) }} />
              </i>
              <b>{a.count}</b>
            </div>
          ))
        ) : (
          <span>暂无缺口</span>
        )}
      </div>
    </Pane>
  );
}
function Metrics({ session }) {
  const [data, setData] = useState(),
    [value, setValue] = useState(defaultFilters),
    [opts, setOpts] = useState(),
    [loading, setLoading] = useState(false),
    [error, setError] = useState("");
  const { message } = App.useApp();
  const query = new URLSearchParams(
    Object.entries(value).filter(([k, v]) => v),
  ).toString();
  useEffect(() => {
    api("options", session)
      .then(setOpts)
      .catch((e) => setError(e.message));
  }, [session]);
  useEffect(() => {
    let stale = false;
    setError("");
    if (
      !value.start_date ||
      !value.end_date ||
      value.end_date < value.start_date
    ) {
      setError("请选择有效日期。");
      setLoading(false);
      return;
    }
    setLoading(true);
    api("metrics?" + query, session)
      .then((d) => {
        if (!stale) setData(d);
      })
      .catch((e) => {
        if (!stale) setError(e.message);
      })
      .finally(() => {
        if (!stale) setLoading(false);
      });
    return () => {
      stale = true;
    };
  }, [session, query]);
  async function download() {
    try {
      save(
        await api("metrics/export?" + query, session, null, true),
        "pier-report.csv",
      );
      message.success("带水印的报表已导出并记录");
    } catch (e) {
      message.error(e.message);
    }
  }
  return (
    <>
      <div className="titlebar">
        <div>
          <h1>运营概览</h1>
          <p>按首次进线日期统计后续转化，时间范围包含首尾两日。</p>
        </div>
        <Button
          type="primary"
          icon={<Icon name="export" />}
          onClick={download}
          disabled={loading || !!error || session.role === "viewer"}
        >
          导出汇总
        </Button>
      </div>
      {opts && <Filter value={value} onChange={setValue} opts={opts} />}
      {error ? (
        <Alert type="warning" message={error} showIcon />
      ) : (
        <Spin spinning={loading}>
          {data && (
            <>
              <Summary data={data} />
              {!data.kpi.entries && (
                <Alert
                  style={{ marginBottom: 16 }}
                  showIcon
                  type="info"
                  message="当前区间没有进线。样例覆盖 2026 年 10 月 1 日至 28 日。"
                />
              )}
              <div className="pair">
                <Pane
                  title="每日进线与报名"
                  hint={
                    <>
                      <span className="key teal">进线</span>
                      <span className="key purple">完成报名</span>
                    </>
                  }
                >
                  <AreaChart
                    data={data.trend.map((d) => ({
                      day: d.day.slice(5).replace("-", "/"),
                      n: d.entries,
                      m: d.completed,
                    }))}
                  />
                </Pane>
                <Funnel f={data.funnel} />
                <Channels rows={data.channels} />
                <Quota rows={data.stations} />
                <Pane
                  title="会话并发峰值"
                  hint={
                    <>
                      <span className="key teal">各小时峰值</span>
                      <span className="key amber">
                        设计容量 {data.concurrency.capacity}
                      </span>
                    </>
                  }
                >
                  <AreaChart
                    data={data.concurrency.peak.map((v, i) => ({
                      day: i + "时",
                      n: v,
                    }))}
                    capacity={data.concurrency.capacity}
                  />
                </Pane>
                <Quality qa={data.qa} />
              </div>
              <footer>
                共 {n(data.events)} 条模拟事件 · 配置 v{data.version} ·
                所有比率按当前样本计算，分母为零时记为 0。
              </footer>
            </>
          )}
        </Spin>
      )}
    </>
  );
}
const stateName = {
  draft: "待复核",
  approved: "已复核",
  published: "生效中",
  superseded: "历史版本",
};
const actName = {
  draft: "新建草稿",
  rollback: "生成回退草稿",
  review: "独立复核",
  publish: "发布",
  export: "导出汇总",
};
const when = (s) => new Date(s).toLocaleString("zh-CN", { hour12: false });
function Config({ session }) {
  const [live, S] = useState(),
    [form, F] = useState(),
    [diff, D] = useState(),
    [busy, B] = useState(false),
    [dirty, changed] = useState(false);
  const { message, modal } = App.useApp();
  const editable = ["admin", "editor"].includes(session.role),
    admin = session.role === "admin",
    review = ["admin", "reviewer"].includes(session.role);
  const load = async () => {
    const result = await api("config", session);
    S(result);
    F(result.body);
    changed(false);
  };
  useEffect(() => {
    load().catch((e) => message.error(e.message));
  }, [session]);
  if (!form) return <Spin />;
  const change = (fn) => {
    const draft = structuredClone(form);
    fn(draft);
    F(draft);
    changed(true);
  };
  const update = (k, i, key, val) =>
    change((d) => {
      d[k][i][key] = val;
      if (key === "level" && val === "L3") d[k][i].model_visible = false;
    });
  const submit = async (path, obj = {}) => {
    try {
      B(true);
      let r = await api("config/" + path, session, obj);
      message.success(
        "v" +
          r.id +
          " " +
          stateName[r.state] +
          (r.mock_received ? "，模拟接收方已确认" : ""),
      );
      D(null);
      await load();
    } catch (e) {
      message.error(e.message);
    } finally {
      B(false);
    }
  };
  const confirm = (title, path) =>
    modal.confirm({
      title,
      content: "仅影响本地合成演示。发布前需要第二个演示身份复核。",
      okText: "确定",
      cancelText: "取消",
      onOk: () => submit(path),
    });
  async function show(r) {
    try {
      D(await api("config/" + r.id + "/diff", session));
    } catch (e) {
      message.error(e.message);
    }
  }
  function shift(i, offset) {
    change((d) => {
      const j = i + offset;
      [d.nodes[i], d.nodes[j]] = [d.nodes[j], d.nodes[i]];
    });
  }
  function policyFile(e, i) {
    let file = e.target.files[0];
    if (!file) return;
    if (file.size > 14000 || !/\.(txt|md)$/i.test(file.name)) {
      message.error("仅接受不超过 14 KB 的模拟文本。");
      return;
    }
    file.text().then((t) => {
      if (t.length > 3000) message.error("内容限 3000 字");
      else update("policies", i, "body", t);
    });
    e.target.value = "";
  }
  const editableGroup = (k, items, render) => (
    <div className="clist">
      {items.map((row, i) => (
        <div className="crow" key={row.key || row.id || row.city || i}>
          {render(row, i, (key, val) => update(k, i, key, val))}
        </div>
      ))}
    </div>
  );
  const parts = [
    {
      label: "采集字段",
      key: "collect",
      children: (
        <Table
          pagination={false}
          rowKey="key"
          dataSource={form.fields}
          scroll={{ x: 680 }}
          size="middle"
          columns={[
            { title: "采集项", render: (_, r) => <b>{labels[r.key]}</b> },
            {
              title: "必填",
              render: (_, r, i) => (
                <Switch
                  checked={r.required}
                  aria-label={labels[r.key] + "必填"}
                  disabled={!editable}
                  onChange={(v) => update("fields", i, "required", v)}
                />
              ),
            },
            {
              title: "分级",
              render: (_, r, i) => (
                <Select
                  value={r.level}
                  options={opt(["L1", "L2", "L3"])}
                  style={{ width: 83 }}
                  disabled={
                    !editable || ["birth_ym", "health_cert"].includes(r.key)
                  }
                  onChange={(v) => update("fields", i, "level", v)}
                />
              ),
            },
            {
              title: "模型可见",
              render: (_, r, i) => (
                <Switch
                  aria-label={labels[r.key] + "模型可见"}
                  checked={r.model_visible}
                  disabled={!editable || r.level === "L3"}
                  onChange={(v) => update("fields", i, "model_visible", v)}
                />
              ),
            },
            {
              title: "保留天数",
              render: (_, r, i) => (
                <InputNumber
                  min={1}
                  max={365}
                  precision={0}
                  value={r.retention_days}
                  disabled={!editable}
                  onChange={(v) => update("fields", i, "retention_days", v)}
                />
              ),
            },
          ]}
        />
      ),
    },
    {
      label: "对话流程",
      key: "flow",
      children: (
        <>
          <p>前 3 个节点用于授权与年龄保护，顺序锁定、不可停用。</p>
          {editableGroup("nodes", form.nodes, (row, i, set) => (
            <>
              <span>0{i + 1}</span>
              <b>{steps[row.key]}</b>
              <Switch
                disabled={!editable || i < 3}
                checked={row.enabled}
                onChange={(v) => set("enabled", v)}
              />
              <Button
                size="small"
                disabled={!editable || i <= 3}
                onClick={() => shift(i, -1)}
              >
                上移
              </Button>
              <Button
                size="small"
                disabled={!editable || i < 3 || i === form.nodes.length - 1}
                onClick={() => shift(i, 1)}
              >
                下移
              </Button>
            </>
          ))}
        </>
      ),
    },
    {
      label: "城市政策",
      key: "policy",
      children: (
        <>
          <p>
            仅用虚构政策演示。修改内容时同时更新版本号。支持 TXT / Markdown。
          </p>
          {form.policies.map((p, i) => (
            <div className="policy" key={p.city}>
              <b>{p.city}</b>
              <Input
                style={{ width: 115 }}
                disabled={!editable}
                value={p.version}
                onChange={(e) =>
                  update("policies", i, "version", e.target.value)
                }
              />
              <input
                type="file"
                disabled={!editable}
                accept=".txt,.md"
                onChange={(e) => policyFile(e, i)}
              />
              <Input.TextArea
                style={{ gridColumn: "1 / -1" }}
                rows={2}
                maxLength={3000}
                value={p.body}
                disabled={!editable}
                onChange={(e) => update("policies", i, "body", e.target.value)}
              />
            </div>
          ))}
        </>
      ),
    },
    {
      label: "站点与容量",
      key: "stations",
      children: (
        <>
          <div className="crow">
            <b>会话设计容量</b>
            <InputNumber
              aria-label="会话设计容量"
              value={form.capacity}
              min={1}
              max={99999}
              precision={0}
              disabled={!editable}
              onChange={(v) => change((d) => (d.capacity = v))}
            />
          </div>
          {editableGroup("stations", form.stations, (r, i, set) => (
            <>
              <span>{r.city}</span>
              <b>{r.name}</b>
              <span>名额</span>
              <InputNumber
                min={0}
                max={99999}
                precision={0}
                disabled={!editable}
                value={r.open_quota}
                onChange={(v) => set("open_quota", v)}
              />
            </>
          ))}
        </>
      ),
    },
    {
      label: "账号与角色",
      key: "roles",
      children: (
        <>
          <p>
            角色调整仅限管理员提交。固定保留管理员，还需至少一个编辑和独立复核人。
          </p>
          {Object.entries(form.roles).map(([actor, role]) => (
            <div className="crow" key={actor}>
              <b>
                {roles[actor]} · {actor}
              </b>
              <Select
                style={{ width: 140 }}
                value={role}
                options={Object.entries(roleLabels)
                  .filter(([v]) => v !== "admin" || actor === "lead")
                  .map(([value, label]) => ({ label, value }))}
                disabled={!admin || actor === "lead"}
                onChange={(v) => change((d) => (d.roles[actor] = v))}
              />
            </div>
          ))}
        </>
      ),
    },
  ];
  return (
    <>
      <div className="titlebar">
        <div>
          <h1>配置与发布</h1>
          <p>
            生效版本 v{live.current} ·
            由编辑起草、另一个身份复核，再发布到模拟接收端。
          </p>
        </div>
        <Button
          onClick={async () => {
            try {
              let x = await api("agent/config", session);
              save(
                new Blob([JSON.stringify(x, null, 2)], {
                  type: "application/json",
                }),
                "pier-public-v" + x.version + ".json",
              );
            } catch (e) {
              message.error(e.message);
            }
          }}
        >
          导出生效配置
        </Button>
      </div>
      <div className="pair editor">
        <Pane
          title="规则编辑"
          hint={editable ? "L3 字段禁止发送给模型" : "当前身份仅可查看和复核"}
        >
          <Tabs items={parts} />
          <div className="actions">
            <Button
              disabled={!dirty}
              onClick={() => {
                F(live.body);
                changed(false);
              }}
            >
              还原编辑
            </Button>
            <Button
              type="primary"
              loading={busy}
              disabled={!dirty || !editable}
              onClick={() =>
                submit("draft", { base_id: live.current, body: form })
              }
            >
              提交草稿
            </Button>
          </div>
        </Pane>
        <Pane title="版本记录" hint="回退同样需要复核">
          <div className="versions">
            {live.history.map((r) => (
              <div key={r.id} className="revision">
                <div>
                  <b>v{r.id}</b>
                  <Tag
                    color={
                      { published: "green", draft: "gold", approved: "blue" }[
                        r.state
                      ]
                    }
                  >
                    {stateName[r.state]}
                  </Tag>
                  <small>{when(r.created_at)}</small>
                </div>
                <p>
                  {roles[r.author]} 提交{" "}
                  {r.reviewer ? "· " + roles[r.reviewer] + " 复核" : ""}
                </p>
                <div>
                  <Button size="small" onClick={() => show(r)}>
                    查看差异
                  </Button>
                  {r.state === "draft" &&
                    review &&
                    r.author !== session.actor &&
                    r.base_id === live.current && (
                      <Button
                        type="primary"
                        size="small"
                        onClick={() => show(r)}
                      >
                        复核
                      </Button>
                    )}
                  {r.state === "approved" &&
                    editable &&
                    r.base_id === live.current && (
                      <Button
                        type="primary"
                        size="small"
                        onClick={() =>
                          confirm("确认发布 v" + r.id + "？", r.id + "/publish")
                        }
                      >
                        发布
                      </Button>
                    )}
                  {r.state === "superseded" && editable && (
                    <Button
                      size="small"
                      onClick={() =>
                        confirm(
                          "以 v" + r.id + " 生成回退草稿？",
                          r.id + "/rollback",
                        )
                      }
                    >
                      回退
                    </Button>
                  )}
                </div>
              </div>
            ))}
          </div>
        </Pane>
      </div>
      <Drawer
        open={!!diff}
        onClose={() => D(null)}
        title={"v" + diff?.base_id + " → v" + diff?.id + " 的变更"}
        width={520}
      >
        {diff?.changes.map((c) => (
          <div className="difference" key={c.path}>
            <code>{c.path}</code>
            <pre>{JSON.stringify(c.before ?? null, null, 2)}</pre>
            <pre>{JSON.stringify(c.after ?? null, null, 2)}</pre>
          </div>
        ))}
        {diff?.state === "draft" &&
          review &&
          diff.author !== session.actor &&
          diff.base_id === live.current && (
            <Button
              type="primary"
              loading={busy}
              onClick={() => submit(diff.id + "/review")}
            >
              通过复核
            </Button>
          )}
      </Drawer>
    </>
  );
}
function Audit({ session }) {
  const [rows, S] = useState([]),
    { message } = App.useApp();
  useEffect(() => {
    api("audit", session)
      .then(S)
      .catch((e) => message.error(e.message));
  }, [session]);
  return (
    <>
      <div className="titlebar">
        <div>
          <h1>操作记录</h1>
          <p>最近 100 项配置变更与报表导出。身份均为本地模拟角色。</p>
        </div>
      </div>
      <Pane title="操作明细" hint="新记录在前">
        <Table
          rowKey="seq"
          dataSource={rows}
          scroll={{ x: 820 }}
          pagination={{ pageSize: 10, showSizeChanger: false }}
          locale={{ emptyText: "暂无操作" }}
          columns={[
            { title: "时间", dataIndex: "made_at", render: when },
            { title: "操作人", dataIndex: "who", render: (k) => roles[k] },
            { title: "操作", dataIndex: "action", render: (k) => actName[k] },
            { title: "版本", dataIndex: "version", render: (v) => "v" + v },
            {
              title: "说明",
              render: (_, r) =>
                r.detail.watermark ||
                (r.detail.based_on ? "基于 v" + r.detail.based_on : "已记录"),
            },
          ]}
        />
      </Pane>
    </>
  );
}
function Portal() {
  const [session, S] = useState(),
    [tab, T] = useState("metrics"),
    [failure, F] = useState("");
  async function login(actor) {
    try {
      let r = await api("demo/session", null, { actor });
      if (r.role === "viewer") T("metrics");
      S(r);
      F("");
    } catch (e) {
      F(e.message);
    }
  }
  useEffect(() => {
    login("lead");
  }, []);
  return (
    <>
      <Header tab={tab} session={session} setTab={T} login={login} />
      <main>
        {failure ? (
          <Alert type="error" message={failure} />
        ) : !session ? (
          <Spin />
        ) : tab === "metrics" ? (
          <Metrics key={session.actor} session={session} />
        ) : tab === "config" ? (
          <Config key={session.actor} session={session} />
        ) : (
          <Audit session={session} />
        )}
      </main>
    </>
  );
}
createRoot(document.getElementById("root")).render(
  <ConfigProvider
    theme={{
      token: {
        colorPrimary: "#00786a",
        colorText: "#163330",
        fontSize: 14,
        controlHeight: 36,
        borderRadius: 8,
        colorBorder: "#dce5e3",
        fontFamily:
          '-apple-system, BlinkMacSystemFont, "PingFang SC", "Microsoft Yahei", sans-serif',
      },
      components: {
        Table: {
          headerBg: "#f4f7f6",
          headerColor: "#5b6b70",
          cellPaddingBlockSM: 12,
        },
        Button: { primaryShadow: "none" },
      },
    }}
  >
    <App>
      <Portal />
    </App>
  </ConfigProvider>,
);
