import { FormEvent, useState } from 'react';

interface AdminLoginPageProps {
  error?: string | null;
  onLogin: (email: string, password: string) => Promise<void>;
  onNavigateCitizen: () => void;
}

export function AdminLoginPage({ error, onLogin, onNavigateCitizen }: AdminLoginPageProps) {
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [submitting, setSubmitting] = useState(false);
  const [loginError, setLoginError] = useState<string | null>(null);

  const handleSubmit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    setLoginError(null);
    setSubmitting(true);
    try {
      await onLogin(email.trim(), password);
    } catch (loginFailure) {
      setLoginError(loginFailure instanceof Error ? loginFailure.message : 'Sign-in failed.');
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <main className="admin-login-page">
      <section className="admin-login-card" aria-labelledby="admin-login-title">
        <p className="admin-login-eyebrow">Nagorik Sheba</p>
        <h1 id="admin-login-title">Admin sign in</h1>
        <p className="admin-login-description">
          Sign in with an admin account provisioned by your system operator.
        </p>

        {(loginError || error) && (
          <div className="admin-login-error" role="alert">
            {loginError || error}
          </div>
        )}

        <form onSubmit={handleSubmit}>
          <label htmlFor="admin-email">Email</label>
          <input
            id="admin-email"
            type="email"
            autoComplete="username"
            required
            maxLength={320}
            value={email}
            onChange={(event) => setEmail(event.target.value)}
          />

          <label htmlFor="admin-password">Password</label>
          <input
            id="admin-password"
            type="password"
            autoComplete="current-password"
            required
            maxLength={1024}
            value={password}
            onChange={(event) => setPassword(event.target.value)}
          />

          <button type="submit" className="btn btn-primary" disabled={submitting}>
            {submitting ? 'Signing in…' : 'Sign in'}
          </button>
        </form>

        <button type="button" className="admin-login-back" onClick={onNavigateCitizen}>
          Return to Citizen Portal
        </button>
      </section>
    </main>
  );
}
