import { NavLink, Outlet, useNavigate } from "react-router-dom";
import { useAuth } from "../auth";
import { Icon, type IconName } from "./ui";

const navItems: Array<{
  to: string;
  label: string;
  icon: IconName;
  adminOnly?: boolean;
}> = [
  { to: "/app/home", label: "工作台", icon: "dashboard" },
  { to: "/app/apps", label: "大模型应用", icon: "spark" },
  { to: "/app/developer", label: "大模型开发平台", icon: "code" },
  { to: "/app/courses", label: "课堂平台", icon: "course" },
  { to: "/app/competitions", label: "竞赛报名系统", icon: "trophy" },
  { to: "/app/admin", label: "管理系统", icon: "settings", adminOnly: true },
];

export function Brand() {
  return (
    <div className="brand">
      <span className="brand-mark">
        <span />
        <span />
      </span>
      <span className="brand-copy">
        <strong>智学云</strong>
        <small>大模型教学平台</small>
      </span>
    </div>
  );
}

export function Layout() {
  const { user, logout, hasRole } = useAuth();
  const navigate = useNavigate();
  if (!user) return null;
  const primaryRole =
    user.roles.find((item) => item.role === "platform_admin") ||
    user.roles.find((item) => item.role === "school_admin") ||
    user.roles.find((item) => item.role === "teacher") ||
    user.roles.find((item) => item.role === "expert") ||
    user.roles[0];

  return (
    <div className="app-shell">
      <header className="topbar">
        <div className="topbar-inner">
          <button className="brand-button" onClick={() => navigate("/app/home")}>
            <Brand />
          </button>
          <nav className="main-nav" aria-label="主导航">
            {navItems
              .filter(
                (item) =>
                  !item.adminOnly ||
                  hasRole("platform_admin", "school_admin"),
              )
              .map((item) => (
                <NavLink
                  key={item.to}
                  to={item.to}
                  className={({ isActive }) =>
                    `nav-link ${isActive ? "active" : ""}`
                  }
                >
                  {item.label}
                </NavLink>
              ))}
          </nav>
          <div className="topbar-actions">
            <div className="user-summary">
              <span className="avatar">{user.display_name.slice(0, 1)}</span>
              <span>
                <strong>{user.display_name}</strong>
                <small>{primaryRole?.label}</small>
              </span>
            </div>
            <button
              className="logout-button"
              onClick={async () => {
                await logout();
                navigate("/login");
              }}
            >
              <Icon name="logout" size={17} />
              退出
            </button>
          </div>
        </div>
      </header>
      <main className="app-main">
        <Outlet />
      </main>
    </div>
  );
}
