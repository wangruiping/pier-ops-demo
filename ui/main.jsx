import React, { useState, useEffect, useRef } from "react";
import { createRoot } from "react-dom/client";
import {
  App,
  ConfigProvider,
  Button,
  Select,
  Input,
  InputNumber,
  Drawer,
  Modal,
  Table,
  Space,
  Alert,
  Form,
  Segmented,
  Progress,
  Spin,
} from "antd";
import html2canvas from "html2canvas";
import "./style.css";

const statusLabel = {
  new: "新线索",
  collecting: "收集中",
  complete: "待安排",
  booked: "已预约",
  interviewed: "已面试",
  hired: "已录用",
  rejected: "已归档",
  handoff: "需人工",
};
const actorLabel = {
  operator: "招聘专员 · A01",
  manager: "站点主管 · M01",
  viewer: "只读访客 · R01",
};
const actionLabel = {
  collecting: "补充信息",
  complete: "确认资料齐全",
  handoff: "转人工跟进",
  interviewed: "已完成面试",
  hired: "人工确认录用",
  rejected: "标记不合适",
};
const fields = {
  start_text: ["到岗时间", ["本周", "下周", "待确认"]],
  job_type: [
    "工作类型",
    { fulltime: "全职", parttime: "兼职", undecided: "待确认" },
  ],
  has_ebike: ["有无电动车", { yes: "有", no: "无", na: "未确认" }],
  health_cert: [
    "健康证",
    {
      unknown: "未确认",
      processing: "办理中",
      holding: "已持有",
      none: "暂无",
    },
  ],
  area_text: ["所在街道", ["北堤街道", "西岸街道", "澄湖街道"]],
  experience_text: ["配送经历", ["无配送经历", "一年以内", "一年以上"]],
  birth_ym: ["出生年月"],
};
const siteNames = { north: "北堤站", lake: "澄湖站", west: "西岸运营站" };
const labels = (o) =>
  Array.isArray(o)
    ? o.map((value) => ({ label: value, value }))
    : Object.entries(o).map(([value, label]) => ({ label, value }));
const dateLocal = (d) =>
  new Date(new Date(d).getTime() + 8 * 3600000).toISOString();
const day = (d) => dateLocal(d).slice(5, 10),
  time = (d) => dateLocal(d).slice(11, 16);
const week = Array.from({ length: 7 }, (_, i) => ({
  date: "01-" + String(4 + i).padStart(2, "0"),
  week: "周" + "一二三四五六日"[i],
}));
const initial = { people: [], bookings: [], sites: [], events: {} };
function badge(k) {
  return (
    <span className={"badge " + k}>
      <i />
      {statusLabel[k]}
    </span>
  );
}
function wm(text) {
  return (
    <div className="water" aria-hidden="true">
      {Array.from({ length: 50 }, (_, i) => (
        <span key={i}>{text}</span>
      ))}
    </div>
  );
}
async function api(session, path, data, method, raw) {
  const headers = {};
  if (session) headers.Authorization = "Bearer " + session.access_token;
  if (data !== undefined) headers["Content-Type"] = raw || "application/json";
  const res = await fetch("/api/v1" + path, {
    method: method || (data === undefined ? "GET" : "POST"),
    headers,
    cache: "no-store",
    credentials: "omit",
    body: raw ? data : JSON.stringify(data),
  });
  const val = await res.json();
  if (!res.ok) throw new Error(val.message || "当前操作未完成，请刷新数据");
  return val;
}
function Desk() {
  const { message } = App.useApp();
  const [role, setRole] = useState("operator"),
    [session, setSession] = useState(null);
  const [{ people, bookings, sites, events }, setData] = useState(initial);
  const [part, setPart] = useState("档案池"),
    [filter, setFilter] = useState({}),
    [busy, setBusy] = useState(false);
  const [p, setP] = useState(null),
    [act, setAct] = useState(null),
    [note, setNote] = useState(""),
    [shown, setShown] = useState(null),
    [edit, setEdit] = useState(false);
  const [options, setOptions] = useState([]),
    [site, setSite] = useState(null),
    [slot, setSlot] = useState(null),
    [quota, setQuota] = useState(null);
  const [allocation, setAllocation] = useState("round_robin"),
    [file, setFile] = useState(null),
    [report, setReport] = useState(null);
  const [form] = Form.useForm();
  const state = useRef(0),
    maskAfter = useRef(null),
    capture = useRef(null),
    serial = useRef(0);
  const active = bookings.filter((b) => b.status === "booked");
  const current = active.find((b) => b.candidate_id === p?.id);
  const writable = role !== "viewer";
  const manager = role === "manager";
  const mutable = writable && !["hired", "rejected"].includes(p?.status);
  const error = (e) => message.error(e.message || "无法连接本地服务");
  const hide = () => {
    serial.current++;
    clearTimeout(maskAfter.current);
    setShown(null);
  };
  const close = () => {
    hide();
    setP(null);
    setNote("");
    setAct(null);
    setEdit(false);
    setFile(null);
  };
  const ctl = (kind) => {
    hide();
    setNote("");
    setAct(kind);
  };
  useEffect(() => {
    const hidden = () => {
      if (document.hidden) hide();
    };
    window.addEventListener("blur", hide);
    document.addEventListener("visibilitychange", hidden);
    return () => {
      clearTimeout(maskAfter.current);
      window.removeEventListener("blur", hide);
      document.removeEventListener("visibilitychange", hidden);
    };
  }, []);
  const load = async (s = session) => {
    const seq = ++state.current;
    const [people, bookings, sites, events] = await Promise.all(
      ["/candidates", "/bookings", "/stations", "/events"].map((path) =>
        api(s, path),
      ),
    );
    if (seq === state.current) setData({ people, bookings, sites, events });
  };
  async function login(actor) {
    close();
    setBusy(true);
    setSession(null);
    setData(initial);
    setRole(actor);
    setFilter({});
    setReport(null);
    try {
      const s = await api(null, "/demo/session", { actor });
      await load(s);
      setSession(s);
    } catch (e) {
      error(e);
    } finally {
      setBusy(false);
    }
  }
  useEffect(() => {
    login("operator");
  }, []);
  async function detail(id) {
    setEdit(false);
    hide();
    try {
      setP(await api(session, "/candidates/" + id));
    } catch (e) {
      error(e);
    }
  }
  async function mutate(path, payload, msg, method, raw) {
    if (busy) return;
    setBusy(true);
    try {
      const val = await api(session, path, payload, method, raw);
      if (act === "import") setReport(val);
      ctl(null);
      setEdit(false);
      setFile(null);
      message.success(msg);
      if (p) await detail(p.id);
      await load();
    } catch (e) {
      error(e);
    } finally {
      setBusy(false);
    }
  }
  async function reveal() {
    if (busy || note.trim().length < 2) return;
    setBusy(true);
    const seq = ++serial.current;
    try {
      const res = await api(session, "/vault/detokenize", {
        token: p.phone_token,
        reason: note.trim(),
      });
      if (seq === serial.current && !document.hidden) {
        setAct(null);
        setNote("");
        setShown(res.value);
        maskAfter.current = setTimeout(hide, 7000);
        await load();
      }
    } catch (e) {
      error(e);
    } finally {
      setBusy(false);
    }
  }
  async function book() {
    try {
      const origin = { 北堤街道: "north", 澄湖街道: "lake", 西岸街道: "west" }[
        p.area_text
      ];
      const next = await api(session, "/stations?origin=" + origin);
      setOptions(next);
      setSlot(null);
      setSite(
        next.find((s) => s.open_quota || s.id === current?.station_id)?.id,
      );
      ctl("book");
    } catch (e) {
      error(e);
    }
  }
  function submit() {
    if (act === "reveal") return reveal();
    if (act === "quota")
      return mutate(
        "/stations/" + site,
        { capacity: quota },
        "名额已更新",
        "PUT",
      );
    if (act === "book")
      return mutate(
        "/bookings",
        {
          candidate_id: p.id,
          station_id: site,
          slot_start: slot,
          previous_booking: current?.id,
        },
        "面试日程已更新",
      );
    if (act === "cancel")
      return mutate(
        "/bookings/" + current.id + "/cancel",
        {},
        "已取消并归还名额",
      );
    if (act === "import") {
      const excel = file.name.toLowerCase().endsWith(".xlsx");
      return mutate(
        "/leads/" +
          (excel ? "xlsx" : "csv") +
          "?assignment=" +
          allocation +
          "&station_id=" +
          site,
        file,
        "导入结果已更新",
        "POST",
        excel
          ? "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
          : "text/csv",
      );
    }
    return mutate(
      "/candidates/" + p.id + "/transition",
      { status: act, reason: note.trim(), booking_id: current?.id },
      "人工确认已记录",
    );
  }
  function openEdit() {
    hide();
    form.setFieldsValue({
      ...p,
      has_ebike: p.has_ebike == null ? "na" : p.has_ebike ? "yes" : "no",
    });
    setEdit(true);
  }
  function save(fields) {
    mutate(
      "/candidates/" + p.id,
      {
        ...fields,
        has_ebike: { yes: true, no: false, na: null }[fields.has_ebike],
      },
      "资料已更新并留痕",
      "PUT",
    );
  }
  async function snapshot() {
    if (p || act || shown || !session || busy) return;
    try {
      const node = capture.current;
      await document.fonts.ready;
      const img = await html2canvas(node, {
        scale: 1.5,
        backgroundColor: "#f0f4f6",
        logging: false,
        ignoreElements: (e) => e.classList.contains("ant-select-dropdown"),
      });
      const link = document.createElement("a");
      link.download = "pier-booking-demo.png";
      link.href = img.toDataURL("image/png");
      link.click();
    } catch (e) {
      error(e);
    }
  }
  const filtered = people.filter(
    (x) =>
      (!filter.search ||
        [x.name, x.phone_mask.slice(-4), x.assignee, x.source_channel].some(
          (t) => t.includes(filter.search.trim()),
        )) &&
      ["station_id", "status", "source_channel", "assignee"].every(
        (f) => !filter[f] || x[f] === filter[f],
      ),
  );
  const update = (k, v) => setFilter({ ...filter, [k]: v });
  const columns = [
    {
      title: "候选人",
      dataIndex: "name",
      render: (n, x) => (
        <button className="who" onClick={() => detail(x.id)}>
          <span className={"letter " + x.station_id}>
            {String(x.serial).padStart(2, "0")}
          </span>
          {n}
        </button>
      ),
    },
    {
      title: "手机 · 已掩码",
      dataIndex: "phone_mask",
      render: (v) => <span className="num">{v}</span>,
    },
    { title: "线索来源", dataIndex: "source_channel" },
    { title: "意向站点", dataIndex: "station_id", render: (v) => siteNames[v] },
    { title: "到岗意向", dataIndex: "intent" },
    { title: "跟进人", dataIndex: "assignee" },
    { title: "进度", dataIndex: "status", render: badge },
    {
      title: "",
      width: 88,
      render: (_, x) => (
        <Button type="link" size="small" onClick={() => detail(x.id)}>
          档案 ↗
        </Button>
      ),
    },
  ];
  const chosen = options.find((s) => s.id === site);
  const mustReason = ["reveal", "rejected"].includes(act);
  const blocked =
    (mustReason && note.trim().length < 2) ||
    (act === "book" && !slot) ||
    (act === "quota" && quota == null) ||
    (act === "import" && !file);
  const actions =
    {
      new: ["collecting", "handoff"],
      collecting: ["complete", "handoff"],
      complete: ["handoff"],
      booked: ["interviewed", "handoff"],
      interviewed: ["handoff", "hired", "rejected"],
      handoff: ["collecting", "complete", "rejected"],
    }[p?.status] || [];
  return (
    <div ref={capture} className="shell">
      <header>
        <div className="headerWrap">
          <div className="brand">
            <svg width="35" height="35" viewBox="0 0 40 40" aria-hidden="true">
              <rect x="1" y="1" width="38" height="38" rx="11" fill="#4ad6b6" />
              <path
                d="M10 24L20 14L30 24M10 31L20 21L30 31"
                fill="none"
                stroke="#082d37"
                strokeWidth="3"
              />
              <circle cx="27" cy="10" r="3" fill="#fff" />
            </svg>
            泊岸 <small>PIER</small>
          </div>
          <nav>
            {["档案池", "面试日程", "站点管理"].map((x) => (
              <button
                key={x}
                className={part === x ? "here" : ""}
                onClick={() => setPart(x)}
              >
                {x}
              </button>
            ))}
          </nav>
          <div className="account">
            <span className="demo">合成数据 · DEMO</span>
            <Select
              aria-label="切换演示身份"
              disabled={busy}
              value={role}
              options={labels(actorLabel)}
              onChange={login}
              style={{ width: 171 }}
            />
          </div>
        </div>
      </header>
      {session && wm(session.watermark)}
      <main>
        <div className="heading">
          <div>
            <p>人才运营　/　{part}</p>
            <h1>{part === "档案池" ? "候选人工作台" : part}</h1>
          </div>
          <Space>
            <Button
              disabled={busy}
              onClick={() => (session ? load().catch(error) : login(role))}
            >
              刷新
            </Button>
            <Button
              disabled={!session || busy || !!p || !!act}
              onClick={snapshot}
            >
              导出演示截图
            </Button>
            <Button
              type="primary"
              disabled={!session || !writable || busy}
              onClick={() => {
                setSite("north");
                setFile(null);
                ctl("import");
              }}
            >
              ＋ 导入线索
            </Button>
          </Space>
        </div>
        {report && (
          <Alert
            showIcon
            closable
            onClose={() => setReport(null)}
            type="success"
            message={
              "已处理 " +
              report.rows +
              " 条，新增 " +
              report.added +
              " 条，跳过 " +
              report.duplicate +
              " 条重复线索"
            }
          />
        )}
        {!session ? (
          <Spin spinning={busy}>
            <div className="card">请选择演示身份，或点击刷新重新连接。</div>
          </Spin>
        ) : (
          <>
            <div className="stats">
              {[
                [people.length, "全部档案", "已按手机令牌去重", "all"],
                [
                  people.filter((x) => x.status === "complete").length,
                  "等待安排",
                  "可确认站点和时段",
                  "complete",
                ],
                [active.length, "已预约", "查看本周日程", "booked"],
                [
                  people.filter((x) => x.status === "handoff").length,
                  "人工跟进",
                  "需专员确认",
                  "handoff",
                ],
              ].map(([v, name, hint, k]) => (
                <button
                  key={k}
                  className={"stat " + k}
                  onClick={() => {
                    setPart(k === "booked" ? "面试日程" : "档案池");
                    setFilter(k === "all" ? {} : { status: k });
                  }}
                >
                  <div>
                    <span>{name}</span>
                    <strong>{v}</strong>
                  </div>
                  <p>
                    {hint} <b>↗</b>
                  </p>
                </button>
              ))}
            </div>
            {part === "档案池" ? (
              <section className="card">
                <div className="line">
                  <h2>
                    候选人列表 <span className="count">{filtered.length}</span>
                  </h2>
                  <span className="hint">
                    仅限虚构编号　·　点击姓名查看档案
                  </span>
                </div>
                <div className="filters">
                  <Input
                    allowClear
                    value={filter.search || ""}
                    onChange={(e) => update("search", e.target.value)}
                    placeholder="姓名、尾号、工号"
                    aria-label="搜索档案"
                    style={{ maxWidth: 255 }}
                  />
                  {[
                    ["station_id", "全部站点", siteNames],
                    ["status", "全部进度", statusLabel],
                    [
                      "source_channel",
                      "全部来源",
                      [...new Set(people.map((x) => x.source_channel))],
                    ],
                    [
                      "assignee",
                      "跟进人",
                      [...new Set(people.map((x) => x.assignee))],
                    ],
                  ].map(([k, caption, o]) => (
                    <Select
                      key={k}
                      aria-label={caption}
                      allowClear
                      placeholder={caption}
                      value={filter[k]}
                      options={labels(o)}
                      onChange={(v) => update(k, v)}
                      style={{ minWidth: 135 }}
                    />
                  ))}
                  <Button type="text" onClick={() => setFilter({})}>
                    清空筛选
                  </Button>
                </div>
                <Table
                  size="middle"
                  rowKey="id"
                  columns={columns}
                  dataSource={filtered}
                  scroll={{ x: 930 }}
                  pagination={{
                    pageSize: 8,
                    showSizeChanger: false,
                    hideOnSinglePage: true,
                  }}
                />
              </section>
            ) : part === "面试日程" ? (
              <Schedule active={active} people={people} onOpen={detail} />
            ) : (
              <Stations
                {...{ sites, manager, events }}
                adjust={(s) => {
                  setSite(s.id);
                  setQuota(s.capacity);
                  ctl("quota");
                }}
              />
            )}
            <footer>
              <span>泊岸 · 本机演示　|　站点时区 UTC+8</span>
              <span>{session.watermark}</span>
            </footer>
          </>
        )}
      </main>
      <Drawer
        width={512}
        open={!!p}
        title={p?.name + "　·　演示档案"}
        onClose={close}
        destroyOnHidden
      >
        {p && (
          <div className="detail">
            {wm(session?.watermark)}
            <div className="line">
              <span>
                {badge(p.status)}　{p.assignee}
              </span>
              <span className="hint">{p.source_channel}</span>
            </div>
            <h3>联系信息</h3>
            <div className="line">
              <strong className="num">{shown || p.phone_mask}</strong>
              {shown ? (
                <Button onClick={hide}>立即隐藏</Button>
              ) : (
                <Button disabled={!writable} onClick={() => ctl("reveal")}>
                  查看演示号码
                </Button>
              )}
            </div>
            <p className="hint">
              {shown
                ? "七秒后或离开窗口自动隐藏，仅为无效号码"
                : "仅展示虚构号码。每次查看须记录理由。"}
            </p>
            <h3>对话摘要 · 模拟</h3>
            <p>{p.summary}</p>
            <Alert
              type={p.start_text === "待确认" ? "warning" : "info"}
              message={
                (p.start_text === "待确认" ? "!　" : "✓　") + p.review_note
              }
            />
            <div className="line">
              <h3>报名档案</h3>
              {!edit && (
                <Button size="small" disabled={!mutable} onClick={openEdit}>
                  修改资料
                </Button>
              )}
            </div>
            {edit ? (
              <Form
                layout="vertical"
                form={form}
                onFinish={save}
                requiredMark={false}
                autoComplete="off"
              >
                <div className="formList">
                  {Object.entries(fields).map(([k, [name, o]]) => (
                    <Form.Item
                      key={k}
                      name={k}
                      label={name}
                      rules={[
                        { required: true, message: "请补充字段" },
                        ...(!o
                          ? [
                              {
                                pattern: /^(19[89]\d|2000)-(0[1-9]|1[0-2])$/,
                                message: "请填 1980 至 2000 年内的演示月份",
                              },
                            ]
                          : []),
                      ]}
                    >
                      {o ? (
                        <Select options={labels(o)} />
                      ) : (
                        <Input maxLength={7} placeholder="YYYY-MM" />
                      )}
                    </Form.Item>
                  ))}
                </div>
                <Space>
                  <Button htmlType="submit" type="primary" loading={busy}>
                    保存并留痕
                  </Button>
                  <Button onClick={() => setEdit(false)}>返回</Button>
                </Space>
              </Form>
            ) : (
              <dl>
                {Object.entries(fields).map(([k, [name, o]]) => (
                  <div key={k}>
                    <dt>{name}</dt>
                    <dd>
                      {k === "has_ebike"
                        ? o[p[k] == null ? "na" : p[k] ? "yes" : "no"]
                        : !o || Array.isArray(o)
                          ? p[k]
                          : o[p[k]]}
                    </dd>
                  </div>
                ))}
                <div>
                  <dt>意向站点</dt>
                  <dd>{siteNames[p.station_id]}</dd>
                </div>
              </dl>
            )}
            <h3>人工操作</h3>
            {current && (
              <p className="appointment">
                {siteNames[current.station_id]}　{day(current.slot_start)}　
                {time(current.slot_start)}
              </p>
            )}
            <Space wrap>
              {["booked", "complete"].includes(p.status) && (
                <Button
                  type="primary"
                  disabled={!mutable || edit}
                  onClick={book}
                >
                  {current ? "更改预约" : "确认面试"}
                </Button>
              )}
              {current && (
                <Button
                  disabled={!mutable || edit}
                  onClick={() => ctl("cancel")}
                >
                  取消预约
                </Button>
              )}
              {actions.map((x) => (
                <Button
                  key={x}
                  danger={x === "rejected"}
                  disabled={
                    !mutable ||
                    edit ||
                    (["hired", "rejected"].includes(x) && !manager)
                  }
                  onClick={() => ctl(x)}
                >
                  {actionLabel[x]}
                </Button>
              ))}
            </Space>
            <p className="hint">
              {!actions.length
                ? "档案已归档。"
                : "仅主管可在面试或人工跟进后确认最终结果。"}
            </p>
            <h3>修改记录</h3>
            {!p.history.length && <p className="hint">还没有手动调整记录</p>}
            {p.history.map((r, i) => (
              <div className="history" key={i}>
                <span>
                  {day(r.stamp)} {time(r.stamp)} ·{" "}
                  {actorLabel[r.actor] || "演示初始化"}
                </span>
                <p>
                  {r.category === "edit"
                    ? Object.entries(r.details)
                        .map(
                          ([k, [a, b]]) =>
                            fields[k][0] + " " + String(a) + " → " + String(b),
                        )
                        .join("，")
                    : r.category === "vault"
                      ? "号码查看 · " + r.details.purpose
                      : r.category === "transition"
                        ? statusLabel[r.details.from] +
                          " → " +
                          statusLabel[r.details.to] +
                          " " +
                          r.details.reason
                        : "更改面试日程"}
                </p>
              </div>
            ))}
          </div>
        )}
      </Drawer>
      <Modal
        title={
          actionLabel[act] ||
          {
            book: current ? "更改预约" : "确认面试",
            cancel: "取消本次面试",
            quota: "调整容量 · " + siteNames[site],
            import: "导入合成线索",
            reveal: "限时查看演示号码",
          }[act]
        }
        open={!!act}
        destroyOnHidden
        onCancel={() => ctl(null)}
        onOk={submit}
        confirmLoading={busy}
        okText="确认操作"
        cancelText="返回"
        okButtonProps={{
          disabled: blocked,
          danger: ["rejected", "cancel"].includes(act),
        }}
      >
        <div className="formModal">
          {act === "book" ? (
            <>
              <p>按街道参考位置和余量推荐，距离为合成坐标直线估算。</p>
              <Select
                aria-label="面试站点"
                value={site}
                style={{ width: "100%" }}
                onChange={(v) => {
                  setSite(v);
                  setSlot(null);
                }}
                options={options.map((x) => ({
                  label:
                    x.name +
                    "　" +
                    x.distance_km +
                    " km　余 " +
                    x.open_quota +
                    " 席",
                  value: x.id,
                  disabled: !x.open_quota && x.id !== current?.station_id,
                }))}
              />
              <p>2027 年 1 月 4 至 10 日 · UTC+8</p>
              <div className="times">
                {week.map((w) => (
                  <div key={w.date}>
                    <strong>
                      {w.week}　{w.date}
                    </strong>
                    {chosen?.slots
                      .filter((x) => day(x.slot_start) === w.date)
                      .map((x) => (
                        <Button
                          key={x.slot_start}
                          disabled={
                            site === current?.station_id &&
                            x.slot_start === current?.slot_start
                          }
                          size="small"
                          type={slot === x.slot_start ? "primary" : "default"}
                          onClick={() => setSlot(x.slot_start)}
                        >
                          {time(x.slot_start)}
                        </Button>
                      ))}
                  </div>
                ))}
              </div>
            </>
          ) : act === "quota" ? (
            <>
              <p>设置站点本周总容量。已用名额须保留。</p>
              <InputNumber
                aria-label="总容量"
                value={quota}
                min={0}
                max={140}
                precision={0}
                onChange={setQuota}
              />
            </>
          ) : act === "import" ? (
            <>
              <p>
                仅限一列 demo_serial，数据为 1–9999 的合成编号，至多 500
                行。支持 CSV 和单表 XLSX。严禁上传真实资料。
              </p>
              <input
                type="file"
                aria-label="选择示例文件"
                accept=".csv,.xlsx"
                onChange={(e) => setFile(e.target.files[0] || null)}
              />
              <p>分配方式</p>
              <Space>
                <Select
                  aria-label="分配规则"
                  value={allocation}
                  onChange={setAllocation}
                  options={labels({
                    round_robin: "轮询分配",
                    area: "按区域",
                    station: "指定站点",
                  })}
                />
                {allocation === "station" && (
                  <Select
                    value={site}
                    aria-label="分配站点"
                    options={labels(siteNames)}
                    onChange={setSite}
                  />
                )}
              </Space>
            </>
          ) : act === "cancel" ? (
            <p>确认释放原预约名额，并退回待安排状态？</p>
          ) : (
            <>
              <p>
                {act === "reveal"
                  ? "填写演示用途。号码仅显示 7 秒。"
                  : act === "rejected"
                    ? "请由主管填写决定理由。确认后档案将归档。"
                    : act === "handoff" && current
                      ? "转人工会释放本次预约名额。"
                      : "请根据人工确认的结果操作。"}
              </p>
              <Input.TextArea
                value={note}
                onChange={(e) => setNote(e.target.value)}
                autoComplete="off"
                maxLength={80}
                placeholder={
                  mustReason
                    ? "演示理由，至少两个字，请勿填写个人信息"
                    : "演示备注，可留空"
                }
                rows={3}
              />
            </>
          )}
        </div>
      </Modal>
    </div>
  );
}
function Schedule({ active, people, onOpen }) {
  const [view, setView] = useState("周视图"),
    [d, setD] = useState("01-04"),
    [station, setStation] = useState();
  const days = week.filter((x) => view === "周视图" || x.date === d);
  return (
    <section className="card">
      <div className="line">
        <h2>2027 年 1 月 4 日 – 10 日</h2>
        <Space>
          <Select
            allowClear
            aria-label="筛选日程站点"
            placeholder="全部站点"
            style={{ width: 140 }}
            value={station}
            onChange={setStation}
            options={labels(siteNames)}
          />
          {view === "日视图" && (
            <Select
              value={d}
              aria-label="面试日期"
              onChange={setD}
              options={week.map((x) => ({
                label: x.date + " " + x.week,
                value: x.date,
              }))}
            />
          )}
          <Segmented
            value={view}
            onChange={setView}
            options={["日视图", "周视图"]}
          />
        </Space>
      </div>
      <div
        className="calendar"
        style={{ gridTemplateColumns: "72px repeat(" + days.length + ",1fr)" }}
      >
        <span>时间</span>
        {days.map((x) => (
          <b key={x.date}>
            {x.week}　{x.date}
          </b>
        ))}
        {["09:00", "11:00", "14:00", "16:00"].map((t) => (
          <React.Fragment key={t}>
            <time>{t}</time>
            {days.map((x) => (
              <div key={x.date}>
                {active
                  .filter(
                    (b) =>
                      (!station || b.station_id === station) &&
                      day(b.slot_start) === x.date &&
                      time(b.slot_start) === t,
                  )
                  .map((b) => (
                    <button onClick={() => onOpen(b.candidate_id)} key={b.id}>
                      {people.find((y) => y.id === b.candidate_id)?.name}{" "}
                      <small>{siteNames[b.station_id]}</small>
                    </button>
                  ))}
              </div>
            ))}
          </React.Fragment>
        ))}
      </div>
    </section>
  );
}
function Stations({ sites, events, manager, adjust }) {
  return (
    <>
      <section className="card">
        <div className="line">
          <h2>本周站点容量</h2>
          <span className="hint">仅主管可以修改站点名额</span>
        </div>
        {sites.map((s) => (
          <div className="station" key={s.id}>
            <div>
              <h3>{s.name}</h3>
              <span className="hint">{s.slots.length} 个未满时段</span>
            </div>
            <Progress
              showInfo={false}
              strokeColor="#109478"
              percent={
                s.capacity
                  ? (100 * (s.capacity - s.open_quota)) / s.capacity
                  : 0
              }
            />
            <span>
              已用 {s.capacity - s.open_quota} / {s.capacity}　·　余{" "}
              {s.open_quota}
            </span>
            <Button disabled={!manager} onClick={() => adjust(s)}>
              调整容量
            </Button>
          </div>
        ))}
      </section>
      <section className="card">
        <div className="line">
          <h2>签名通知 · 本机回环</h2>
          <span className="hint">刷新后更新，未连接实际系统</span>
        </div>
        <p>
          累计 {events.total} 条　　已确认 {events.sent} 条　　发送尝试{" "}
          {events.attempts || 0} 次　　接收端去重后 {events.received} 条
        </p>
      </section>
    </>
  );
}
createRoot(document.getElementById("root")).render(
  <ConfigProvider
    theme={{
      token: {
        colorPrimary: "#087761",
        colorText: "#162d36",
        borderRadius: 8,
        fontFamily:
          '-apple-system, BlinkMacSystemFont, "PingFang SC", "Microsoft YaHei", sans-serif',
      },
      components: { Table: { headerBg: "#f3f6f8", rowHoverBg: "#f2fbf9" } },
    }}
  >
    <App>
      <Desk />
    </App>
  </ConfigProvider>,
);
