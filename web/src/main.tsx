import { createRoot } from "react-dom/client";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { AppFrame } from "./components/AppFrame";
import { useWorkspace } from "./hooks/useWorkspace";
import { useIntake } from "./hooks/useIntake";
import { CheckCircle2 } from "lucide-react";
import { SignIn } from "./pages/SignIn";
import { Procurement } from "./pages/Procurement";
import { Inspect } from "./pages/Inspect";
import { Intake } from "./pages/Intake";
import { Portfolio } from "./pages/Portfolio";
import { Rules } from "./pages/Rules";
import { Manager } from "./pages/Manager";
import { Performance } from "./pages/Performance";
import { Register } from "./pages/Register";
import { QueueSummary } from "./components/ReviewTiming";
import { SignInRequired, setWorkspace } from "./services/workspace";
import { Loading, Confirm } from "./components/ui";
import "./style.css";
const q = new QueryClient();
function App() {
  const workspace = useWorkspace();
  const {
    d,
    e,
    refetch,
    open,
    run,
    page,
    id,
    stage,
    initialStatus,
    search,
    filter,
    error,
    tol,
    setTol,
    sim,
    simulate,
    manager,
    requestManager,
    drawer,
    setDrawer,
    info,
    setInfo,
    toast,
    setToast,
    ask,
    confirm,
  } = workspace;
  const {
    busy,
    delivery,
    setDelivery,
    sample,
    upload,
    invoices,
    queueSet,
    resetDemo,
    sendBatch,
  } = useIntake(workspace);
  if (e instanceof SignInRequired) return <SignIn demo={e.demo} />;
  if (!d) return <Loading error={e?.message} retry={refetch} />;
  const staff = d.access.role !== "demo";
  setWorkspace(staff);
  const manage = !staff || d.access.role === "manager";
  const jobs = d.jobs,
    byId = new Map(jobs.map((x: any) => [x.id, x])),
    review = d.operations.order.map((s: string) => byId.get(s)).filter(Boolean);
  const shared = { d, open, review, jobs, manage, staff, run };
  return (
    <AppFrame {...{ ...shared, page, id, drawer, setDrawer, info, setInfo }}>
      {manager && !d.publicDemo && (
        <Confirm
          close={() => requestManager(false)}
          title="Manager access required"
          label="Use key"
          body={
            <label>
              Manager key
              <input type="password" id="manager-code" autoComplete="off" />
              <small>
                This reloads the workspace. Repeat the action after signing in.
              </small>
            </label>
          }
          apply={async () => {
            const code = (
              document.getElementById("manager-code") as HTMLInputElement
            ).value.trim();
            if (code) {
              sessionStorage.setItem("manager", code);
              location.reload();
            }
          }}
        />
      )}
      {ask && <Confirm {...ask} close={() => confirm(null)} />}
      {toast && (
        <div role="status" className="toast">
          <CheckCircle2 />
          {toast}
        </div>
      )}
      {(error || e) && (
        <p className="error" role="alert">
          {error || e?.message}
          {e && (
            <button className="outline" onClick={() => refetch()}>
              Retry
            </button>
          )}
        </p>
      )}
      {page === 0 && <Portfolio {...{ ...shared, sample, busy }} />}
      {page === 1 && !id && (
        <Intake
          {...{
            ...shared,
            sample,
            busy,
            invoices,
            delivery,
            queueSet,
            resetDemo,
            sendBatch,
            setDelivery,
          }}
        />
      )}
      {id && (
        <Inspect
          member={d.access}
          stage={stage}
          key={id}
          id={id}
          run={run}
          goBack={() => open(1)}
        />
      )}
      {page === 3 && <QueueSummary summary={d.operations} />}
      {(page === 2 || page === 3) && (
        <Register
          {...{ ...shared, search, filter, page, initialStatus }}
          key={page}
        />
      )}
      {page === 4 && (
        <Procurement
          {...{ d, upload, open, refetch }}
          manage={manage && !d.publicDemo}
        />
      )}
      {(page === 5 || page === 7) && (
        <Rules
          {...{
            ...shared,
            page,
            tol,
            setTol,
            sim,
            simulate,
            confirm,
            setToast,
          }}
        />
      )}
      {page === 8 && manage && <Manager jobs={jobs} open={open} />}
      {page === 6 && <Performance jobs={jobs} open={open} />}
    </AppFrame>
  );
}
createRoot(document.getElementById("root")!).render(
  <QueryClientProvider client={q}>
    <App />
  </QueryClientProvider>,
);
