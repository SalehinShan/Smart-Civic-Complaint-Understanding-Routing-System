import { FormEvent, useEffect, useState } from 'react';
import {
  AdminAccount,
  AdminDepartment,
  createAdminAccount,
  getAdminDepartments,
} from '../services/api';

interface AdminAccountCreatePageProps {
  onToast: (message: string) => void;
}

export function AdminAccountCreatePage({ onToast }: AdminAccountCreatePageProps) {
  const [departments, setDepartments] = useState<AdminDepartment[]>([]);
  const [departmentsError, setDepartmentsError] = useState<string | null>(null);
  const [email, setEmail] = useState('');
  const [fullName, setFullName] = useState('');
  const [password, setPassword] = useState('');
  const [role, setRole] = useState<AdminAccount['role']>('analyst');
  const [departmentId, setDepartmentId] = useState('');
  const [submitting, setSubmitting] = useState(false);

  useEffect(() => {
    let active = true;
    getAdminDepartments()
      .then((items) => {
        if (active) setDepartments(items);
      })
      .catch((error: unknown) => {
        if (active) {
          setDepartmentsError(error instanceof Error ? error.message : 'Could not load departments.');
        }
      });
    return () => {
      active = false;
    };
  }, []);

  const departmentRequired = role === 'dept_admin' || role === 'officer';

  const handleSubmit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    setSubmitting(true);
    try {
      const created = await createAdminAccount({
        email: email.trim(),
        fullName: fullName.trim(),
        password,
        role,
        departmentId: departmentRequired ? Number(departmentId) : null,
      });
      setEmail('');
      setFullName('');
      setPassword('');
      setDepartmentId('');
      onToast(`Admin account created for ${created.email}.`);
    } catch (error) {
      onToast(error instanceof Error ? error.message : 'Could not create the account.');
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <section className="card admin-account-card" aria-labelledby="create-admin-title">
      <h2 id="create-admin-title">Register an admin account</h2>
      <p>
        Only a signed-in super admin can register another account. New users can sign in
        after their account is created here.
      </p>

      {departmentsError && <div className="admin-login-error" role="alert">{departmentsError}</div>}

      <form onSubmit={handleSubmit}>
        <label htmlFor="new-admin-name">Full name</label>
        <input
          id="new-admin-name"
          autoComplete="name"
          required
          maxLength={200}
          value={fullName}
          onChange={(event) => setFullName(event.target.value)}
        />

        <label htmlFor="new-admin-email">Email</label>
        <input
          id="new-admin-email"
          type="email"
          autoComplete="email"
          required
          maxLength={320}
          value={email}
          onChange={(event) => setEmail(event.target.value)}
        />

        <label htmlFor="new-admin-password">Temporary password</label>
        <input
          id="new-admin-password"
          type="password"
          autoComplete="new-password"
          required
          minLength={12}
          maxLength={1024}
          value={password}
          onChange={(event) => setPassword(event.target.value)}
        />
        <small>Use at least 12 characters. Share the password securely with the new admin.</small>

        <label htmlFor="new-admin-role">Role</label>
        <select
          id="new-admin-role"
          value={role}
          onChange={(event) => setRole(event.target.value as AdminAccount['role'])}
        >
          <option value="analyst">Analyst (read-only)</option>
          <option value="officer">Officer</option>
          <option value="dept_admin">Department admin</option>
          <option value="super_admin">Super admin</option>
        </select>

        {departmentRequired && (
          <>
            <label htmlFor="new-admin-department">Department</label>
            <select
              id="new-admin-department"
              required
              disabled={departments.length === 0 || Boolean(departmentsError)}
              value={departmentId}
              onChange={(event) => setDepartmentId(event.target.value)}
            >
              <option value="">Select a department</option>
              {departments.map((department) => (
                <option key={department.id} value={department.id}>
                  {department.name}
                </option>
              ))}
            </select>
          </>
        )}

        <button type="submit" className="btn btn-primary" disabled={submitting || Boolean(departmentsError)}>
          {submitting ? 'Creating account…' : 'Create admin account'}
        </button>
      </form>
    </section>
  );
}
