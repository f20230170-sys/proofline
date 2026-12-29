import { useState as state } from "react";
import { switchUser, key } from "../services/workspace";
import { Brand } from "../components/ui";
export function SignIn({ demo }: { demo: boolean }) {
  const [failed, setFailed] = state(false);
  const [code, setCode] = state("");
  const [pending, setPending] = state(false);
  return (
    <main className="signin">
      <div className="pitch">
        <Brand />
        <h2>
          Intelligent invoice automation.
          <br />
          <span>Evidence behind every decision.</span>
        </h2>
        <p>
          Match invoices to orders, catch discrepancies and give reviewers the
          original document behind each check.
        </p>
        <div className="paper">
          <small>Synthetic example · Not payable</small>
          <b>Invoice · PO-101</b>
          <div className="scanline" />
          <p>
            6 × ₹50,000 <strong>₹3,00,000</strong>
          </p>
          <p>
            Tax · 18% <strong>₹54,000</strong>
          </p>
          <p>
            Total <strong>₹3,54,000</strong>
          </p>
        </div>
      </div>
      <form
        onSubmit={async (event) => {
          event.preventDefault();
          setPending(true);
          if (!demo) return switchUser(code.trim());
          setFailed(false);
          try {
            const res = await fetch("/api/demo/login", { method: "POST" });
            const session = res.ok && (await res.json()).session;
            if (!session) throw Error();
            switchUser(session);
          } catch {
            setPending(false);
            setFailed(true);
          }
        }}
      >
        <Brand />
        <h1>Open workspace</h1>
        {demo ? (
          failed && <p role="alert">Unable to log in. Refresh and try again.</p>
        ) : (
          <>
            <p>Your individual key selects your workspace and permissions.</p>
            <label htmlFor="workspace-key">Workspace key</label>
            <input
              id="workspace-key"
              type="password"
              autoComplete="off"
              required
              value={code}
              onChange={(event) => setCode(event.target.value)}
            />
            {key && (
              <p role="alert">Key not recognised. Check your individual key.</p>
            )}
          </>
        )}
        <button disabled={pending || (!demo && !code.trim())}>
          {pending ? "Signing in…" : demo ? "Log in" : "Sign in"}
        </button>
      </form>
    </main>
  );
}
