import { useEffect, useState, type FormEvent } from "react";
import { get, patch, post } from "../api";
import { useAuth } from "../auth";
import {
  Badge,
  errorMessage,
  formatDate,
  Icon,
  LoadingBlock,
  Modal,
  type IconName,
} from "../components/ui";
import { useToast } from "../toast";
import type {
  AuditLog,
  Dashboard,
  RoleCode,
  School,
  User,
} from "../types";

const roleOptions: Array<{ value: RoleCode; label: string }> = [
  { value: "platform_admin", label: "平台管理员" },
  { value: "school_admin", label: "校管理员" },
  { value: "teacher", label: "教学教师" },
  { value: "competition_advisor", label: "竞赛指导老师" },
  { value: "expert", label: "竞赛专家" },
  { value: "student", label: "学生" },
];

type AdminTab = "overview" | "users" | "resources" | "audit";

export function AdminPage() {
  const { hasRole, user: currentUser } = useAuth();
  const isPlatform = hasRole("platform_admin");
  const { showToast } = useToast();
  const [tab, setTab] = useState<AdminTab>("overview");
  const [dashboard, setDashboard] = useState<Dashboard | null>(null);
  const [users, setUsers] = useState<User[]>([]);
  const [schools, setSchools] = useState<School[]>([]);
  const [auditLogs, setAuditLogs] = useState<AuditLog[]>([]);
  const [loading, setLoading] = useState(true);
  const [search, setSearch] = useState("");
  const [roleFilter, setRoleFilter] = useState("");
  const [createOpen, setCreateOpen] = useState(false);
  const [schoolOpen, setSchoolOpen] = useState(false);
  const [editing, setEditing] = useState<User | null>(null);
  const [schoolForm, setSchoolForm] = useState({ name: "", code: "" });
  const [createForm, setCreateForm] = useState({
    username: "",
    display_name: "",
    password: "Demo@123456",
    email: "",
    school_id: "",
    roles: ["student"] as RoleCode[],
    storage_quota_mb: 1024,
    compute_quota_hours: 20,
  });
  const [editForm, setEditForm] = useState({
    display_name: "",
    status: "active",
    roles: [] as RoleCode[],
    storage_quota_mb: 1024,
    compute_quota_hours: 20,
    password: "",
  });

  const load = async () => {
    setLoading(true);
    try {
      const [userData, schoolData] = await Promise.all([
        get<User[]>("/users"),
        get<School[]>("/schools"),
      ]);
      setUsers(userData);
      setSchools(schoolData);
      if (isPlatform) {
        const [dashboardData, logs] = await Promise.all([
          get<Dashboard>("/admin/dashboard"),
          get<AuditLog[]>("/admin/audit"),
        ]);
        setDashboard(dashboardData);
        setAuditLogs(logs);
      }
    } catch (error) {
      showToast(errorMessage(error), "error");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    void load();
  }, []);

  const filteredUsers = users.filter((entry) => {
    const text = `${entry.username} ${entry.display_name} ${entry.email ?? ""}`.toLowerCase();
    return (
      text.includes(search.toLowerCase()) &&
      (!roleFilter ||
        entry.roles.some((item) => item.role === roleFilter))
    );
  });

  const submitCreate = async (event: FormEvent) => {
    event.preventDefault();
    try {
      await post("/users", {
        ...createForm,
        email: createForm.email || null,
        school_id: createForm.school_id || null,
      });
      showToast("账号创建成功");
      setCreateOpen(false);
      setCreateForm((current) => ({
        ...current,
        username: "",
        display_name: "",
        email: "",
      }));
      await load();
    } catch (error) {
      showToast(errorMessage(error), "error");
    }
  };

  const createSchool = async (event: FormEvent) => {
    event.preventDefault();
    try {
      await post("/schools", schoolForm);
      showToast("学校配置已创建");
      setSchoolOpen(false);
      setSchoolForm({ name: "", code: "" });
      await load();
    } catch (error) {
      showToast(errorMessage(error), "error");
    }
  };

  const openEdit = (entry: User) => {
    setEditing(entry);
    setEditForm({
      display_name: entry.display_name,
      status: entry.status,
      roles: entry.roles.map((item) => item.role),
      storage_quota_mb: entry.storage_quota_mb,
      compute_quota_hours: entry.compute_quota_hours,
      password: "",
    });
  };

  const submitEdit = async (event: FormEvent) => {
    event.preventDefault();
    if (!editing) return;
    try {
      await patch(`/users/${editing.id}`, {
        display_name: editForm.display_name,
        status: editForm.status,
        roles: editForm.roles,
        storage_quota_mb: Number(editForm.storage_quota_mb),
        compute_quota_hours: Number(editForm.compute_quota_hours),
        ...(editForm.password ? { password: editForm.password } : {}),
      });
      showToast("账号信息已更新");
      setEditing(null);
      await load();
    } catch (error) {
      showToast(errorMessage(error), "error");
    }
  };

  const updateQuota = async (
    entry: User,
    storage_quota_mb: number,
    compute_quota_hours: number,
  ) => {
    try {
      await patch(`/users/${entry.id}`, { storage_quota_mb, compute_quota_hours });
      showToast("资源配额已更新");
      await load();
    } catch (error) {
      showToast(errorMessage(error), "error");
    }
  };

  if (loading) return <LoadingBlock label="正在读取管理数据" />;

  return (
    <div className="page-container admin-page">
      <section className="admin-title-row">
        <div>
          <span className="eyebrow">ADMINISTRATION</span>
          <h1>{isPlatform ? "管理系统" : "本校管理"}</h1>
          <p>
            {isPlatform
              ? "统一管理账号、身份授权、资源配额与平台服务。"
              : "查看本校账号，并在竞赛页面处理队伍校审。"}
          </p>
        </div>
        <div className="admin-tabs">
          <button
            className={tab === "overview" ? "active" : ""}
            onClick={() => setTab("overview")}
          >
            总览
          </button>
          <button
            className={tab === "users" ? "active" : ""}
            onClick={() => setTab("users")}
          >
            用户管理
          </button>
          {isPlatform && (
            <>
              <button
                className={tab === "resources" ? "active" : ""}
                onClick={() => setTab("resources")}
              >
                资源配额
              </button>
              <button
                className={tab === "audit" ? "active" : ""}
                onClick={() => setTab("audit")}
              >
                操作记录
              </button>
            </>
          )}
        </div>
      </section>

      {tab === "overview" && (
        <>
          <section className="admin-card-grid">
            <AdminActionCard
              icon="monitor"
              title="系统健康监控"
              description={
                isPlatform
                  ? "实时查看 API、数据库与本地存储状态"
                  : "平台健康监控由平台管理员维护"
              }
              onClick={() => isPlatform && setTab("resources")}
            />
            <AdminActionCard
              icon="user"
              title="用户管理"
              description={
                isPlatform
                  ? "查看、增加、停用教师和学生账号"
                  : "查看本校教师和学生账号"
              }
              onClick={() => setTab("users")}
            />
            <AdminActionCard
              icon="server"
              title="资源分配"
              description={
                isPlatform
                  ? "为教师和学生分配存储与算力额度"
                  : "资源配额由平台管理员统一分配"
              }
              onClick={() => isPlatform && setTab("resources")}
            />
          </section>

          {isPlatform && dashboard && (
            <div className="admin-insight-grid">
              <section className="panel">
                <div className="panel-heading">
                  <div>
                    <span className="eyebrow">HEALTH</span>
                    <h2>服务运行状态</h2>
                  </div>
                  <Badge tone="green">运行正常</Badge>
                </div>
                <div className="health-list">
                  {dashboard.services.map((service) => (
                    <div key={service.name}>
                      <span className="health-icon">
                        <Icon
                          name={
                            service.name.includes("存储")
                              ? "server"
                              : "activity"
                          }
                          size={19}
                        />
                      </span>
                      <span>
                        <strong>{service.name}</strong>
                        <small>{service.detail}</small>
                      </span>
                      <Badge tone="green">正常</Badge>
                    </div>
                  ))}
                </div>
              </section>
              <section className="panel">
                <div className="panel-heading">
                  <div>
                    <span className="eyebrow">ACCOUNTS</span>
                    <h2>用户概览</h2>
                  </div>
                </div>
                <div className="admin-number-grid">
                  <div>
                    <strong>{dashboard.users.total}</strong>
                    <span>全部账号</span>
                  </div>
                  <div>
                    <strong>{dashboard.users.active}</strong>
                    <span>有效账号</span>
                  </div>
                  <div>
                    <strong>{dashboard.users.online}</strong>
                    <span>当前在线</span>
                  </div>
                  <div>
                    <strong>{dashboard.pending_teams}</strong>
                    <span>待校审队伍</span>
                  </div>
                </div>
              </section>
            </div>
          )}
        </>
      )}

      {tab === "users" && (
        <section className="panel">
          <div className="table-toolbar">
            <div>
              <h2>用户账号</h2>
              <p>共 {filteredUsers.length} 个账号</p>
            </div>
            <div className="toolbar-actions">
              <label className="search-box">
                <Icon name="search" size={17} />
                <input
                  placeholder="搜索账号或姓名"
                  value={search}
                  onChange={(event) => setSearch(event.target.value)}
                />
              </label>
              <select
                value={roleFilter}
                onChange={(event) => setRoleFilter(event.target.value)}
              >
                <option value="">全部身份</option>
                {roleOptions.map((role) => (
                  <option key={role.value} value={role.value}>
                    {role.label}
                  </option>
                ))}
              </select>
              {isPlatform && (
                <>
                  <button
                    className="button button-secondary"
                    onClick={() => setSchoolOpen(true)}
                  >
                    <Icon name="plus" size={17} />
                    新增学校
                  </button>
                  <button
                    className="button button-primary"
                    onClick={() => setCreateOpen(true)}
                  >
                    <Icon name="plus" size={17} />
                    新增账号
                  </button>
                </>
              )}
            </div>
          </div>
          <div className="data-table-wrap">
            <table className="data-table">
              <thead>
                <tr>
                  <th>用户</th>
                  <th>学校</th>
                  <th>身份</th>
                  <th>状态</th>
                  <th>创建时间</th>
                  {isPlatform && <th className="align-right">操作</th>}
                </tr>
              </thead>
              <tbody>
                {filteredUsers.map((entry) => (
                  <tr key={entry.id}>
                    <td>
                      <div className="table-user">
                        <span className="avatar small">
                          {entry.display_name.slice(0, 1)}
                        </span>
                        <span>
                          <strong>{entry.display_name}</strong>
                          <small>
                            @{entry.username}
                            {entry.email ? ` · ${entry.email}` : ""}
                          </small>
                        </span>
                      </div>
                    </td>
                    <td>{entry.school?.name ?? "平台级"}</td>
                    <td>
                      <div className="tag-row">
                        {entry.roles.map((role) => (
                          <Badge
                            key={`${entry.id}-${role.role}`}
                            tone={role.role.includes("admin") ? "violet" : "blue"}
                          >
                            {role.label}
                          </Badge>
                        ))}
                      </div>
                    </td>
                    <td>
                      <Badge tone={entry.status === "active" ? "green" : "red"}>
                        {entry.status === "active" ? "有效" : "已停用"}
                      </Badge>
                    </td>
                    <td>{formatDate(entry.created_at)}</td>
                    {isPlatform && (
                      <td className="align-right">
                        <button
                          className="small-button"
                          onClick={() => openEdit(entry)}
                        >
                          编辑
                        </button>
                      </td>
                    )}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      )}

      {tab === "resources" && isPlatform && (
        <section className="panel">
          <div className="table-toolbar">
            <div>
              <h2>资源配额</h2>
              <p>
                已使用 {dashboard?.storage.used_mb ?? 0} MB / 分配总额{" "}
                {dashboard?.storage.quota_mb ?? 0} MB
              </p>
            </div>
          </div>
          <div className="resource-grid">
            {users.map((entry) => (
              <ResourceCard
                key={entry.id}
                user={entry}
                onSave={(storage, compute) =>
                  updateQuota(entry, storage, compute)
                }
              />
            ))}
          </div>
        </section>
      )}

      {tab === "audit" && isPlatform && (
        <section className="panel">
          <div className="panel-heading">
            <div>
              <span className="eyebrow">AUDIT</span>
              <h2>最近操作记录</h2>
            </div>
            <Badge tone="blue">{auditLogs.length} 条</Badge>
          </div>
          <div className="audit-list">
            {auditLogs.map((log) => (
              <div key={log.id} className="audit-item">
                <span className="audit-dot" />
                <div>
                  <strong>{log.actor_name ?? "系统"}</strong>
                  <span>{actionLabel(log.action)}</span>
                  {log.detail && <small>{log.detail}</small>}
                </div>
                <time>{formatDate(log.created_at)}</time>
              </div>
            ))}
          </div>
        </section>
      )}

      <Modal
        open={createOpen}
        title="新增用户账号"
        onClose={() => setCreateOpen(false)}
        width="660px"
      >
        <form className="grid-form" onSubmit={submitCreate}>
          <label>
            登录账号
            <input
              required
              value={createForm.username}
              onChange={(event) =>
                setCreateForm({ ...createForm, username: event.target.value })
              }
            />
          </label>
          <label>
            姓名
            <input
              required
              value={createForm.display_name}
              onChange={(event) =>
                setCreateForm({ ...createForm, display_name: event.target.value })
              }
            />
          </label>
          <label>
            初始密码
            <input
              required
              type="password"
              value={createForm.password}
              onChange={(event) =>
                setCreateForm({ ...createForm, password: event.target.value })
              }
            />
          </label>
          <label>
            学校
            <select
              value={createForm.school_id}
              onChange={(event) =>
                setCreateForm({ ...createForm, school_id: event.target.value })
              }
            >
              <option value="">平台级 / 暂不绑定</option>
              {schools.map((school) => (
                <option key={school.id} value={school.id}>
                  {school.name}
                </option>
              ))}
            </select>
          </label>
          <label className="span-2">
            邮箱
            <input
              type="email"
              value={createForm.email}
              onChange={(event) =>
                setCreateForm({ ...createForm, email: event.target.value })
              }
            />
          </label>
          <fieldset className="span-2">
            <legend>业务身份（可多选）</legend>
            <div className="checkbox-grid">
              {roleOptions.map((role) => (
                <label key={role.value} className="check-label">
                  <input
                    type="checkbox"
                    checked={createForm.roles.includes(role.value)}
                    onChange={(event) => {
                      const roles = event.target.checked
                        ? [...createForm.roles, role.value]
                        : createForm.roles.filter((item) => item !== role.value);
                      setCreateForm({ ...createForm, roles });
                    }}
                  />
                  {role.label}
                </label>
              ))}
            </div>
          </fieldset>
          <label>
            存储额度（MB）
            <input
              type="number"
              min="0"
              value={createForm.storage_quota_mb}
              onChange={(event) =>
                setCreateForm({
                  ...createForm,
                  storage_quota_mb: Number(event.target.value),
                })
              }
            />
          </label>
          <label>
            算力额度（小时）
            <input
              type="number"
              min="0"
              value={createForm.compute_quota_hours}
              onChange={(event) =>
                setCreateForm({
                  ...createForm,
                  compute_quota_hours: Number(event.target.value),
                })
              }
            />
          </label>
          <div className="form-actions span-2">
            <button
              type="button"
              className="button button-secondary"
              onClick={() => setCreateOpen(false)}
            >
              取消
            </button>
            <button className="button button-primary">创建账号</button>
          </div>
        </form>
      </Modal>

      <Modal
        open={schoolOpen}
        title="新增学校"
        onClose={() => setSchoolOpen(false)}
      >
        <form className="stack-form" onSubmit={createSchool}>
          <label>
            学校名称
            <input
              required
              value={schoolForm.name}
              onChange={(event) =>
                setSchoolForm({ ...schoolForm, name: event.target.value })
              }
              placeholder="如：知行大学"
            />
          </label>
          <label>
            学校编码
            <input
              required
              value={schoolForm.code}
              onChange={(event) =>
                setSchoolForm({
                  ...schoolForm,
                  code: event.target.value.toUpperCase(),
                })
              }
              placeholder="如：ZXU"
            />
          </label>
          <div className="form-actions">
            <button
              type="button"
              className="button button-secondary"
              onClick={() => setSchoolOpen(false)}
            >
              取消
            </button>
            <button className="button button-primary">创建学校</button>
          </div>
        </form>
      </Modal>

      <Modal
        open={Boolean(editing)}
        title={`编辑账号 · ${editing?.display_name ?? ""}`}
        onClose={() => setEditing(null)}
      >
        <form className="grid-form" onSubmit={submitEdit}>
          <label>
            姓名
            <input
              value={editForm.display_name}
              onChange={(event) =>
                setEditForm({ ...editForm, display_name: event.target.value })
              }
            />
          </label>
          <label>
            账号状态
            <select
              value={editForm.status}
              onChange={(event) =>
                setEditForm({ ...editForm, status: event.target.value })
              }
            >
              <option value="active">有效</option>
              <option value="disabled">停用</option>
            </select>
          </label>
          <fieldset className="span-2">
            <legend>业务身份</legend>
            <div className="checkbox-grid">
              {roleOptions.map((role) => (
                <label key={role.value} className="check-label">
                  <input
                    type="checkbox"
                    checked={editForm.roles.includes(role.value)}
                    onChange={(event) => {
                      const roles = event.target.checked
                        ? [...editForm.roles, role.value]
                        : editForm.roles.filter((item) => item !== role.value);
                      setEditForm({ ...editForm, roles });
                    }}
                  />
                  {role.label}
                </label>
              ))}
            </div>
          </fieldset>
          <label>
            存储额度（MB）
            <input
              type="number"
              min="0"
              value={editForm.storage_quota_mb}
              onChange={(event) =>
                setEditForm({
                  ...editForm,
                  storage_quota_mb: Number(event.target.value),
                })
              }
            />
          </label>
          <label>
            算力额度（小时）
            <input
              type="number"
              min="0"
              value={editForm.compute_quota_hours}
              onChange={(event) =>
                setEditForm({
                  ...editForm,
                  compute_quota_hours: Number(event.target.value),
                })
              }
            />
          </label>
          <label className="span-2">
            重置密码（留空则不修改）
            <input
              type="password"
              value={editForm.password}
              onChange={(event) =>
                setEditForm({ ...editForm, password: event.target.value })
              }
            />
          </label>
          <div className="form-actions span-2">
            <button
              type="button"
              className="button button-secondary"
              onClick={() => setEditing(null)}
            >
              取消
            </button>
            <button className="button button-primary">保存修改</button>
          </div>
        </form>
      </Modal>

      {!isPlatform && currentUser && (
        <p className="permission-note">
          当前为校管理员：仅展示已核验学校的账号，账号授权及资源配额由平台管理员执行。
        </p>
      )}
    </div>
  );
}

function AdminActionCard({
  icon,
  title,
  description,
  onClick,
}: {
  icon: IconName;
  title: string;
  description: string;
  onClick: () => void;
}) {
  return (
    <button className="admin-action-card" onClick={onClick}>
      <div>
        <Icon name={icon} size={20} />
        <strong>{title}</strong>
      </div>
      <p>{description}</p>
    </button>
  );
}

function ResourceCard({
  user,
  onSave,
}: {
  user: User;
  onSave: (storage: number, compute: number) => Promise<void>;
}) {
  const [storage, setStorage] = useState(user.storage_quota_mb);
  const [compute, setCompute] = useState(user.compute_quota_hours);
  const [saving, setSaving] = useState(false);
  return (
    <article className="resource-card">
      <div className="resource-user">
        <span className="avatar small">{user.display_name.slice(0, 1)}</span>
        <span>
          <strong>{user.display_name}</strong>
          <small>@{user.username} · {user.school?.name ?? "平台级"}</small>
        </span>
      </div>
      <div className="resource-inputs">
        <label>
          存储 MB
          <input
            type="number"
            min="0"
            value={storage}
            onChange={(event) => setStorage(Number(event.target.value))}
          />
        </label>
        <label>
          算力小时
          <input
            type="number"
            min="0"
            value={compute}
            onChange={(event) => setCompute(Number(event.target.value))}
          />
        </label>
      </div>
      <button
        className="small-button"
        disabled={saving}
        onClick={async () => {
          setSaving(true);
          await onSave(storage, compute);
          setSaving(false);
        }}
      >
        {saving ? "保存中…" : "更新配额"}
      </button>
    </article>
  );
}

function actionLabel(action: string): string {
  const labels: Record<string, string> = {
    "auth.login": "登录了平台",
    "auth.logout": "退出了平台",
    "user.create": "创建了用户账号",
    "user.update": "更新了用户账号",
    "course.create": "创建了课程",
    "course.material.upload": "上传了课程资料",
    "assignment.create": "发布了课程任务",
    "assignment.submit": "提交了课程任务",
    "assignment.grade": "批阅了课程任务",
    "team.create": "创建了竞赛队伍",
    "team.review": "审核了竞赛队伍",
    "submission.finalize": "正式提交了竞赛作品",
    "expert.assign": "指派了竞赛专家",
    "team.score": "提交了竞赛评分",
    "team.promote": "操作了队伍晋级",
  };
  return labels[action] ?? action.replaceAll(".", " ");
}
