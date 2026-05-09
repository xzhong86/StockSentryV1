import { useState, type FormEvent } from "react";
import { Bot } from "lucide-react";
import { login, saveSession, type Session } from "../services/api";

type LoginPageProps = {
  onLogin: (session: Session) => void;
};

export function LoginPage({ onLogin }: LoginPageProps) {
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [isSubmitting, setIsSubmitting] = useState(false);

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setIsSubmitting(true);
    setError(null);
    try {
      const session = await login(username, password);
      saveSession(session);
      onLogin(session);
    } catch (err) {
      setError(err instanceof Error ? err.message : "登录失败");
    } finally {
      setIsSubmitting(false);
    }
  }

  return (
    <main className="login-page">
      <section className="login-panel">
        <div className="login-brand">
          <div className="brand-mark"><Bot size={20} /></div>
          <div>
            <strong>StockSentry</strong>
            <span>A 股个人投资助手</span>
          </div>
        </div>
        <h1 className="login-title">登录</h1>
        <form className="login-form" onSubmit={handleSubmit}>
          <label>
            用户名
            <input
              autoComplete="username"
              required
              value={username}
              onChange={(event) => setUsername(event.target.value)}
            />
          </label>
          <label>
            密码
            <input
              autoComplete="current-password"
              required
              type="password"
              value={password}
              onChange={(event) => setPassword(event.target.value)}
            />
          </label>
          {error ? <p className="error-text">{error}</p> : null}
          <button className="primary-button" disabled={isSubmitting} type="submit">
            {isSubmitting ? "登录中" : "登录"}
          </button>
        </form>
        <p className="login-note">登录会话有效期为 24 小时。用户账号通过后台工具创建。</p>
      </section>
    </main>
  );
}
