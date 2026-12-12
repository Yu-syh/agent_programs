import { useState, type FormEvent } from "react";
import { useNavigate } from "react-router-dom";
import { useAuth } from "../auth";
import { Brand } from "../components/Layout";
import { errorMessage, Icon } from "../components/ui";

const demoAccounts = [
  ["admin", "平台管理员"],
  ["teacher", "教师"],
  ["student", "学生"],
  ["expert", "专家"],
  ["schooladmin", "校管理员"],
];

export function LoginPage() {
  const { login } = useAuth();
  const navigate = useNavigate();
  const [username, setUsername] = useState("admin");
  const [password, setPassword] = useState("Demo@123456");
  const [error, setError] = useState("");
  const [submitting, setSubmitting] = useState(false);

  const submit = async (event: FormEvent) => {
    event.preventDefault();
    setError("");
    setSubmitting(true);
    try {
      await login(username, password);
      navigate("/app/home");
    } catch (reason) {
      setError(errorMessage(reason));
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="login-page">
      <section className="login-story">
        <Brand />
        <div className="login-story-inner">
          <span className="eyebrow light">ONE CAMPUS · ONE IDENTITY</span>
          <h1>
            从一堂课，
            <br />
            到一场真实的竞赛。
          </h1>
          <p>
            用统一身份连接教学、参赛与评审。让学习过程可沉淀，让竞赛过程可验证。
          </p>
          <div className="story-stats">
            <div>
              <strong>统一</strong>
              <span>用户与身份边界</span>
            </div>
            <div>
              <strong>全程</strong>
              <span>教学与竞赛流程</span>
            </div>
            <div>
              <strong>可信</strong>
              <span>授权与操作留痕</span>
            </div>
          </div>
        </div>
        <div className="orbit orbit-a" />
        <div className="orbit orbit-b" />
        <div className="login-glow" />
      </section>
      <section className="login-panel">
        <div className="login-form-wrap">
          <span className="eyebrow">WELCOME BACK</span>
          <h2>登录教学平台</h2>
          <p className="login-lead">一个账号，进入课程、竞赛与管理空间。</p>
          <form onSubmit={submit} className="stack-form">
            <label>
              登录账号
              <div className="input-with-icon">
                <Icon name="user" size={18} />
                <input
                  value={username}
                  onChange={(event) => setUsername(event.target.value)}
                  autoComplete="username"
                  required
                />
              </div>
            </label>
            <label>
              登录密码
              <div className="input-with-icon">
                <Icon name="key" size={18} />
                <input
                  type="password"
                  value={password}
                  onChange={(event) => setPassword(event.target.value)}
                  autoComplete="current-password"
                  required
                />
              </div>
            </label>
            {error && <div className="form-error">{error}</div>}
            <button className="button button-primary button-wide" disabled={submitting}>
              {submitting ? "正在登录…" : "进入平台"}
              <Icon name="arrow" size={18} />
            </button>
          </form>
          <div className="demo-accounts">
            <span>快速填充演示账号</span>
            <div>
              {demoAccounts.map(([account, label]) => (
                <button
                  key={account}
                  type="button"
                  className={username === account ? "selected" : ""}
                  onClick={() => {
                    setUsername(account);
                    setPassword("Demo@123456");
                  }}
                >
                  {label}
                </button>
              ))}
            </div>
          </div>
        </div>
        <p className="login-footnote">智学云教育科技 · 教学与竞赛一体化平台</p>
      </section>
    </div>
  );
}
