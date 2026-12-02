import { useEffect, useState } from 'react';
import { CheckCircle2 } from 'lucide-react';
import { CATEGORY_MAP } from './data/seed';
import { Lang } from './data/i18n';
import { CategoryCode, ComplaintRecord } from './types/complaint';
import {
  addComplaintNote,
  AdminAccount,
  ApiError,
  deleteComplaint,
  getAdminDashboard,
  getCurrentAdmin,
  loginAdmin,
  logoutAdmin,
  routeComplaint,
  submitComplaintToBackend,
} from './services/api';
import { AppPortal, CitizenHeader, CitizenRoute } from './components/CitizenHeader';
import { SubmitComplaintPage } from './pages/SubmitComplaintPage';
import { SubmissionConfirmationPage } from './pages/SubmissionConfirmationPage';
import { TrackStatusPage } from './pages/TrackStatusPage';
import { HowItWorksPage } from './pages/HowItWorksPage';
import { AdminDashboardPage } from './pages/AdminDashboardPage';
import { AdminLoginPage } from './pages/AdminLoginPage';

function parseHashLocation(): { portal: AppPortal; citizenRoute: CitizenRoute } {
  const hash = window.location.hash.replace(/^#/, '') || '/';
  if (hash.startsWith('/admin')) return { portal: 'admin', citizenRoute: 'submit' };
  if (hash.startsWith('/model-lab')) return { portal: 'admin', citizenRoute: 'submit' };
  if (hash.startsWith('/track')) return { portal: 'citizen', citizenRoute: 'track' };
  if (hash.startsWith('/confirmation')) return { portal: 'citizen', citizenRoute: 'confirmation' };
  if (hash.startsWith('/how-it-works')) return { portal: 'citizen', citizenRoute: 'how-it-works' };
  return { portal: 'citizen', citizenRoute: 'submit' };
}

export function App() {
  const initial = parseHashLocation();
  const [portal, setPortal] = useState<AppPortal>(initial.portal);
  const [citizenRoute, setCitizenRoute] = useState<CitizenRoute>(initial.citizenRoute);
  const [lang, setLang] = useState<Lang>('bn');
  const [complaints, setComplaints] = useState<ComplaintRecord[]>([]);
  const [adminComplaints, setAdminComplaints] = useState<ComplaintRecord[]>([]);
  const [adminAccount, setAdminAccount] = useState<AdminAccount | null>(null);
  const [adminChecking, setAdminChecking] = useState(false);
  const [adminLoadError, setAdminLoadError] = useState<string | null>(null);
  const [latestComplaintId, setLatestComplaintId] = useState<string>('');
  const [trackedCode, setTrackedCode] = useState<string>('');
  const [toastMsg, setToastMsg] = useState<string | null>(null);

  useEffect(() => {
    document.documentElement.lang = lang;
  }, [lang]);

  useEffect(() => {
    const onHashChange = () => {
      const next = parseHashLocation();
      setPortal(next.portal);
      setCitizenRoute(next.citizenRoute);
    };
    window.addEventListener('hashchange', onHashChange);
    return () => window.removeEventListener('hashchange', onHashChange);
  }, []);

  useEffect(() => {
    if (portal !== 'admin') return;

    let active = true;
    setAdminChecking(true);
    setAdminLoadError(null);
    getCurrentAdmin()
      .then(async (account) => {
        const dashboard = await getAdminDashboard();
        if (active) {
          setAdminAccount(account);
          setAdminComplaints(dashboard.complaints);
        }
      })
      .catch((error: unknown) => {
        if (!active) return;
        setAdminAccount(null);
        setAdminComplaints([]);
        if (!(error instanceof ApiError && error.status === 401)) {
          setAdminLoadError(error instanceof Error ? error.message : 'Could not load admin portal.');
        }
      })
      .finally(() => {
        if (active) setAdminChecking(false);
      });

    return () => {
      active = false;
    };
  }, [portal]);

  const showToast = (msg: string) => {
    setToastMsg(msg);
  };

  useEffect(() => {
    if (!toastMsg) return;
    const t = setTimeout(() => setToastMsg(null), 3200);
    return () => clearTimeout(t);
  }, [toastMsg]);

  const navigateCitizen = (route: CitizenRoute) => {
    setPortal('citizen');
    setCitizenRoute(route);
    window.location.hash = route === 'submit' ? '/' : `/${route}`;
    window.scrollTo({ top: 0, behavior: 'smooth' });
  };

  const navigatePortal = (nextPortal: AppPortal) => {
    setPortal(nextPortal);
    if (nextPortal !== 'admin') setAdminComplaints([]);
    if (nextPortal === 'admin') window.location.hash = '/admin';
    else window.location.hash = citizenRoute === 'submit' ? '/' : `/${citizenRoute}`;
    window.scrollTo({ top: 0, behavior: 'smooth' });
  };

  const handleSubmitComplaint = async (payload: {
    text: string;
    inputMode: 'text' | 'voice';
    areaText: string;
    phone?: string;
    photoName?: string;
    audioDurationSec?: number;
    audioUrl?: string;
  }) => {
    const created = await submitComplaintToBackend(payload);
    setComplaints((prev) => [created, ...prev]);
    setLatestComplaintId(created.id);
    setTrackedCode(created.trackingCode);
    navigateCitizen('confirmation');
  };

  const handleCitizenCorrectCategory = (complaintId: string, newCategory: CategoryCode) => {
    const meta = CATEGORY_MAP[newCategory];
    setComplaints((prev) =>
      prev.map((c) =>
        c.id === complaintId
          ? {
              ...c,
              category: newCategory,
              categorySource: 'citizen',
              citizenCorrected: true,
              departmentEn: meta.departmentEn,
              departmentBn: meta.departmentBn,
            }
          : c,
      ),
    );
  };

  const handleAdminLogin = async (email: string, password: string) => {
    const account = await loginAdmin(email, password);
    setAdminLoadError(null);
    setAdminChecking(true);
    try {
      const dashboard = await getAdminDashboard();
      setAdminAccount(account);
      setAdminComplaints(dashboard.complaints);
    } catch (error) {
      try {
        await logoutAdmin();
      } catch (logoutError) {
        throw new Error(
          `${error instanceof Error ? error.message : 'Could not load the admin dashboard.'} ` +
            `The session could not be revoked: ${
              logoutError instanceof Error ? logoutError.message : 'unknown error'
            }`,
        );
      }
      throw error;
    } finally {
      setAdminChecking(false);
    }
  };

  const handleAdminLogout = async () => {
    await logoutAdmin();
    setAdminAccount(null);
    setAdminComplaints([]);
  };

  const refreshAdminComplaints = async () => {
    const dashboard = await getAdminDashboard();
    setAdminComplaints(dashboard.complaints);
  };

  const handleAdminConfirmRoute = async (complaintId: string, finalCategory: CategoryCode) => {
    await routeComplaint(complaintId, finalCategory);
    await refreshAdminComplaints();
  };

  const handleAddNote = async (complaintId: string, note: string, isPublic: boolean) => {
    await addComplaintNote(complaintId, note, isPublic);
    await refreshAdminComplaints();
  };

  const handleDeleteComplaint = async (complaintId: string) => {
    await deleteComplaint(complaintId);
    setAdminComplaints((prev) => prev.filter((complaint) => complaint.id !== complaintId));
    setComplaints((prev) => prev.filter((complaint) => complaint.id !== complaintId));
  };

  const handleEscalate = (complaintId: string, reason: string) => {
    setComplaints((prev) =>
      prev.map((c) =>
        c.id === complaintId
          ? {
              ...c,
              status: 'escalated',
              departmentNote: `Escalated to Ward Councillor's office: ${reason}`,
            }
          : c,
      ),
    );
  };

  const latestComplaint =
    complaints.find((c) => c.id === latestComplaintId) || complaints[0];
  const activeCitizenRoute =
    citizenRoute === 'confirmation' && !latestComplaint ? 'submit' : citizenRoute;

  useEffect(() => {
    if (citizenRoute === 'confirmation' && !latestComplaint) {
      window.location.hash = '/';
    }
  }, [citizenRoute, latestComplaint]);

  return (
    <>
      {portal === 'citizen' && (
        <>
          <CitizenHeader
            lang={lang}
            onToggleLang={() => setLang((l) => (l === 'bn' ? 'en' : 'bn'))}
            activeRoute={activeCitizenRoute}
            onNavigateCitizen={navigateCitizen}
            onNavigatePortal={navigatePortal}
          />

          {activeCitizenRoute === 'submit' && (
            <SubmitComplaintPage
              lang={lang}
              onSubmitComplaint={handleSubmitComplaint}
              onGoTrack={() => navigateCitizen('track')}
            />
          )}

          {activeCitizenRoute === 'confirmation' && latestComplaint && (
            <SubmissionConfirmationPage
              lang={lang}
              complaint={latestComplaint}
              onCorrectCategory={handleCitizenCorrectCategory}
              onViewStatus={(code) => {
                setTrackedCode(code);
                navigateCitizen('track');
              }}
              onFileAnother={() => navigateCitizen('submit')}
              onToast={showToast}
            />
          )}

          {activeCitizenRoute === 'track' && (
            <TrackStatusPage
              lang={lang}
              complaints={complaints}
              initialTrackingCode={trackedCode}
              onEscalate={handleEscalate}
              onToast={showToast}
            />
          )}

          {activeCitizenRoute === 'how-it-works' && (
            <HowItWorksPage
              onStartComplaint={() => navigateCitizen('submit')}
            />
          )}
        </>
      )}

      {portal === 'admin' && adminChecking && (
        <main className="admin-login-page" role="status">Checking admin session…</main>
      )}

      {portal === 'admin' && !adminChecking && !adminAccount && (
        <AdminLoginPage
          error={adminLoadError}
          onLogin={handleAdminLogin}
          onNavigateCitizen={() => navigatePortal('citizen')}
        />
      )}

      {portal === 'admin' && !adminChecking && adminAccount && (
        <AdminDashboardPage
          admin={adminAccount}
          complaints={adminComplaints}
          onConfirmAndRoute={handleAdminConfirmRoute}
          onAddNote={handleAddNote}
          onDeleteComplaint={handleDeleteComplaint}
          onLogout={handleAdminLogout}
          onNavigatePortal={navigatePortal}
          onToast={showToast}
        />
      )}

      {toastMsg && (
        <div className="toast-banner" role="status" aria-live="polite">
          <CheckCircle2 size={16} aria-hidden="true" />
          <span>{toastMsg}</span>
        </div>
      )}
    </>
  );
}

export default App;
