import { useEffect, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { api } from "../services/workspace";
import type { Confirmation } from "../components/ui";
import { nav } from "../data/navigation";

export function useWorkspace() {
  const [stage, track] = useState<number | null>(null),
    [initialStatus, selectStatus] = useState("");
  const [page, go] = useState(0),
    [id, setId] = useState(""),
    [search, filter] = useState(""),
    [error, err] = useState(""),
    [tol, setTol] = useState("2"),
    [sim, simulate] = useState<any>(null);
  const {
    data: d,
    error: e,
    refetch,
  } = useQuery({
    queryKey: ["overview"],
    queryFn: () => api("/overview?insights=true"),
    refetchInterval: 3000,
    retry: false,
  });
  function open(
    n: number,
    i = "",
    find = "",
    stage: number | null = null,
    verdict = "",
  ) {
    track(stage);
    selectStatus(verdict);
    go(n);
    setId(i);
    filter(find);
    setDrawer(false);
    simulate(null);
    setTol(d?.rules.tolerance || "2");
    setToast("");
    err("");
    window.scrollTo(0, 0);
  }
  async function run(f: () => Promise<unknown>) {
    try {
      err("");
      await f();
      await refetch();
    } catch (e) {
      err(e instanceof Error ? e.message : "Request failed");
    }
  }
  const [manager, requestManager] = useState(false);
  useEffect(() => {
    const ask = () => requestManager(true);
    window.addEventListener("proofline:manager", ask);
    return () => window.removeEventListener("proofline:manager", ask);
  }, []);
  const [drawer, setDrawer] = useState(false),
    [info, setInfo] = useState(false),
    [toast, setToast] = useState("");
  const [ask, confirm] = useState<Confirmation | null>(null);
  useEffect(() => {
    document.title = (id ? "Invoice inspection" : nav[page]) + " · Proofline";
    const close = (ev: KeyboardEvent) => {
      if (ev.key === "Escape") {
        setDrawer(false);
        setInfo(false);
      }
    };
    window.addEventListener("keydown", close);
    return () => window.removeEventListener("keydown", close);
  }, [page, id]);
  useEffect(() => {
    if (!toast) return;
    const h = setTimeout(() => setToast(""), 4000);
    return () => clearTimeout(h);
  }, [toast]);
  useEffect(() => {
    if (d?.rules.version) setTol(d.rules.tolerance);
  }, [d?.rules.version]);
  return {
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
    err,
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
  };
}
