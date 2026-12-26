"use client";

import "./research.css";
import dynamic from "next/dynamic";
import Link from "next/link";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { useEffect, useSyncExternalStore } from "react";
import { ChevronDown, Plus, FolderKanban, FlaskConical } from "@/kit/icons";
import { MenuItem } from "@/workspace/ui";
import { ALL_REGIONS, useLayout } from "@/workspace/layout";
import { useWorkspace } from "@/workspace/WorkspaceShell";
import { useDo, useMeta, useOpen, useProject, useProjects, type PageId, type Project } from "./api";
import { ago } from "./format";
import { Home, openRun } from "./home/Home";
import { Join } from "./home/Join";
import { Start } from "./home/Start";
import { hrefOf, PAGES, STUDY_PAGES } from "./pages";
import { Busy, Menu, Nothing } from "./parts";
import { StudyPage } from "./study/StudyPage";

const Data = dynamic(() => import("./data/Data").then((m) => m.Data), { loading: () => <Busy /> });
const Library = dynamic(() => import("./library/Library").then((m) => m.Library), { loading: () => <Busy /> });
const Notebook = dynamic(() => import("./notebook/Notebook").then((m) => m.Notebook), { ssr: false, loading: () => <Busy /> });
const Paper = dynamic(() => import("./paper/Paper").then((m) => m.Paper), { ssr: false, loading: () => <Busy /> });

const never = () => () => undefined;

export function ResearchApp() {
  const path = usePathname() ?? "/research", [, , slug, sub] = path.split("/"), router = useRouter();
  const here = (PAGES.find((p) => p.id === slug)?.id ?? "home") as PageId;
  const mounted = useSyncExternalStore(never, () => true, () => false);
  const id = useOpen((s) => s.project), project = useProject(mounted ? id : null), meta = useMeta();
  const { registerPalette, setCrumb } = useWorkspace(), open = project.data, act = useDo();

  useEffect(() => { useLayout.setState({ regions: [] }); return () => { useLayout.setState({ regions: ALL_REGIONS }); }; }, []);
  useEffect(() => { setCrumb(PAGES.find((p) => p.id === here)?.label ?? ""); }, [here, setCrumb]);
  // A project deleted in another window is let go.
  useEffect(() => { if (project.error && (project.error as { status?: number }).status === 404) useOpen.getState().open(null); }, [project.error]);
  useEffect(() => {
    registerPalette("research", [
      ...PAGES.map((p) => ({ id: `rs-${p.id}`, group: "Research", label: p.label, icon: p.icon, meta: p.ask, run: () => router.push(hrefOf(p.id)) })),
      ...(meta.data?.studies ?? []).map((s) => ({ id: `rs-study-${s.id}`, group: "Studies", label: s.question, icon: FlaskConical, meta: s.method, keywords: [s.method, s.words], run: () => router.push(hrefOf(s.page, `/${s.id}`)) })),
      ...(open ? open.runs.slice(0, 200).map((r) => ({ id: `rs-run-${r.id}`, group: "Your results", label: r.title || r.name, icon: FlaskConical, meta: ago(r.created), keywords: [r.said, r.question], run: () => { openRun(open.id, r); router.push(hrefOf(r.page, `/${r.study}`)); } })) : []),
      ...(open ? open.tables.map((t) => ({ id: `rs-table-${t.id}`, group: "Your data", label: t.name, icon: FolderKanban, meta: `${t.rows.toLocaleString("en-US")} rows`, run: () => { useOpen.getState().pick(open.id, t.id); router.push("/research/data"); } })) : []),
      ...(open ? [{ id: "rs-note", group: "Research", label: "Note a thought in the diary", icon: Plus, meta: "", keywords: ["quick note"], run: () => { const text = window.prompt("Your note")?.trim(); if (text) void act.change(open.id, { state: { diary: [...((open.state.diary as object[] | undefined) ?? []), { at: Date.now() / 1000, text }] } }); } }] : []),
    ]);
    return () => registerPalette("research", []);
  }, [registerPalette, router, meta.data, open]); // eslint-disable-line react-hooks/exhaustive-deps

  const code = useSearchParams()?.get("join");
  const waiting = !mounted || (id && project.isLoading);
  return (
    <div className="rs">
      <Nav here={here} project={project.data} />
      <main className="island rs-main">
        {waiting ? <Busy /> : code ? <Join code={code} project={project.data} /> : project.error && id ? <Nothing said="The research service is not answering. Start the backend and try again."><button type="button" className="btn" onClick={() => void project.refetch()}>Try again</button></Nothing>
          : !project.data ? <Start />
            : here === "home" ? <Home project={project.data} />
              : here === "data" ? <Data project={project.data} />
                : here === "notebook" ? <Notebook key={project.data.id} project={project.data} />
                : here === "library" ? <Library project={project.data} />
                : here === "paper" ? <Paper project={project.data} />
                  : STUDY_PAGES.includes(here) ? <StudyPage page={here} study={sub} project={project.data} />
                    : <Nothing said="This page is being built." />}
      </main>
    </div>
  );
}

function Nav({ here, project }: { here: PageId; project?: Project }) {
  const router = useRouter(), old = project?.runs.filter((r) => r.stale).length ?? 0;
  return (
    <nav className="island nav rs-nav" aria-label="Research">
      <Picker project={project} />
      <div className="nav-list rs-links">
        {PAGES.map((p) => { const Icon = p.icon; return (
          <div key={p.id} className={p.first ? "nav-div" : undefined}>
            <Link href={hrefOf(p.id)} className="nav-item" aria-current={here === p.id ? "page" : undefined}><Icon size={15} strokeWidth={1.7} /><span className="label">{p.label}</span>
              {p.id === "paper" && old ? <span className="dot warn" title={`${old} results are out of date`} /> : null}</Link>
          </div>); })}
      </div>
      <select className="input rs-jump" aria-label="Page" value={here} onChange={(e) => router.push(hrefOf(e.target.value as PageId))}>{PAGES.map((p) => <option key={p.id} value={p.id}>{p.label}</option>)}</select>
    </nav>
  );
}

function Picker({ project }: { project?: Project }) {
  const list = useProjects(), act = useDo(), router = useRouter(), open = useOpen((s) => s.open);
  const go = (id: string | null) => { open(id); router.push("/research"); };
  return (
    <Menu className="rs-pick" width={280} title="Project" label={<><span>{project?.name ?? "No project"}</span><ChevronDown size={13} /></>}>
      {(list.data ?? []).slice(0, 12).map((p) => <MenuItem key={p.id} icon={<FolderKanban size={14} />} onClick={() => go(p.id)}>{p.name}</MenuItem>)}
      {list.data?.length ? <hr /> : null}
      <MenuItem icon={<Plus size={14} />} onClick={() => go(null)}>New project</MenuItem>
      <MenuItem icon={<FlaskConical size={14} />} onClick={() => void act.example().then((p) => p && router.push("/research"))}>Open a finished example</MenuItem>
    </Menu>
  );
}
