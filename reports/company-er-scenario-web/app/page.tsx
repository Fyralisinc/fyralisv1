'use client';

import { Badge } from '@/components/ui/badge';
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card';
import { Tabs, TabsContent, TabsList, TabsTrigger } from '@/components/ui/tabs';
import {
  AlertCircle,
  CheckCircle2,
  Database,
  Eraser,
  History,
  LoaderCircle,
  Play,
  RotateCcw,
} from 'lucide-react';
import { useEffect, useState } from 'react';

const API = 'http://127.0.0.1:8765/api/runs';
const EXAMPLE = `Slack: <@U100> approved the Atlas launch.

Jira: ATLAS-42 is ready for launch.

GitHub: Maya approved pull request 17 for Atlas.

Document launch-brief: Maya Chen approved Atlas.

Document exec-note: Maya Chen approved Atlas.`;

type Outcome = {
  mention: string;
  candidate_kinds: string[];
  extraction_method: string;
  disposition: string;
  resolution_state: string;
  object_ids: string[];
  provisional_identity_id: string | null;
};
type Step = {
  sequence: number;
  source_type: string;
  source_instance: string;
  content: string;
  elapsed_ms: number;
  outcomes: Outcome[];
  database_after_step: Record<string, number>;
};
type ObjectRow = {
  object_id: string;
  object_kind: string;
  canonical_name: string;
  object_version: number;
};
type ProvisionalRow = {
  provisional_identity_id: string;
  candidate_kind: string;
  proposed_name: string;
  status: string;
  canonical_object_id: string | null;
  observation_count: number;
  evidence_count: number;
  source_instance_count: number;
  authorization_basis: string | null;
};
type SourceReference = {
  object_id: string;
  source_instance_id: string;
  reference_namespace: string;
  reference_value: string;
};
type ResolutionRow = {
  observation_id: string;
  evidence_id: string;
  source_type: string;
  source_item_key: string;
  mention_text: string;
  candidate_kinds: string[];
  extraction_method: string;
  resolution_state: string;
  resolution_basis: string | null;
  object_id: string | null;
  canonical_name: string | null;
  object_kind: string | null;
  provisional_identity_id: string | null;
  provisional_name: string | null;
  provisional_status: string | null;
  ambiguity_case_id: string | null;
  ambiguity_reasons: string[] | null;
  ambiguity_candidates: unknown[] | null;
  ambiguity_effect: { reason?: string; effect_kind?: string } | null;
};
type Summary = {
  events: number;
  mentions: number;
  canonical_objects: number;
  canonical_object_categories: Record<string, number>;
  provisional_identities: number;
  promoted_provisional_identities: number;
  open_provisional_identities: number;
  resolved_mentions: number;
  ambiguous_mentions: number;
  ambiguous_objects: number;
  provider_calls: number;
  csep_assessments: number;
};
type RunReceipt = {
  run_id: string;
  created_at: string;
  state_mode: 'clean' | 'existing';
  tenant_id: string;
  scenario_text: string;
  evaluation_context?: string;
  llm?: { enabled: boolean; model_id: string | null; provider_calls: number };
  steps: Step[];
  resolution_rows?: ResolutionRow[];
  final_tables: {
    objects: ObjectRow[];
    provisional_identities: ProvisionalRow[];
    source_references: SourceReference[];
  };
  runtime_summary?: Summary;
  summary: Summary;
};

export default function Home() {
  const [scenario, setScenario] = useState(EXAMPLE);
  const [mode, setMode] = useState<'clean' | 'existing'>('clean');
  const [runs, setRuns] = useState<RunReceipt[]>([]);
  const [selected, setSelected] = useState<RunReceipt | null>(null);
  const [running, setRunning] = useState(false);
  const [error, setError] = useState('');

  useEffect(() => {
    fetch(API)
      .then((response) => response.json())
      .then((value) => {
        const data = value as { runs: RunReceipt[] };
        setRuns(data.runs);
        setSelected(data.runs[0] ?? null);
      })
      .catch(() =>
        setError(
          'The local ER service is not available. Restart the report with npm run dev.',
        ),
      );
  }, []);

  async function runScenario() {
    setRunning(true);
    setError('');
    try {
      const response = await fetch(API, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          scenario_text: scenario,
          state_mode: mode,
          enable_ai: true,
        }),
      });
      const data = (await response.json()) as RunReceipt | { error: string };
      if (!response.ok)
        throw new Error('error' in data ? data.error : 'Run failed');
      const receipt = data as RunReceipt;
      setRuns((current) => [receipt, ...current]);
      setSelected(receipt);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : 'Run failed');
    } finally {
      setRunning(false);
    }
  }

  return (
    <main className="min-h-screen bg-[#f4f7fa] text-[#102334]">
      <header className="border-b border-slate-200 bg-[#071624] text-white">
        <div className="mx-auto flex max-w-[1500px] items-center justify-between px-5 py-4 sm:px-8">
          <div>
            <div className="text-lg font-semibold">Fyralis ER workbench</div>
            <div className="text-sm text-slate-400">
              Company scenario runner
            </div>
          </div>
          <Badge className="border-cyan-400/30 bg-cyan-400/10 text-cyan-300">
            <Database className="mr-1 h-3.5 w-3.5" /> Local PostgreSQL
          </Badge>
        </div>
      </header>

      <div className="mx-auto grid max-w-[1500px] gap-6 px-5 py-6 xl:grid-cols-[430px_minmax(0,1fr)] sm:px-8">
        <aside className="space-y-5">
          <Card className="border-slate-200 shadow-sm">
            <CardHeader className="pb-3">
              <CardTitle className="text-lg">Scenario input</CardTitle>
              <p className="text-sm leading-6 text-muted-foreground">
                Paste source-labelled paragraphs. Slack channels, Jira issues,
                GitHub records, and document filenames are preserved; “Known…”
                evaluation notes are excluded from Evidence.
              </p>
            </CardHeader>
            <CardContent className="space-y-5">
              <textarea
                aria-label="Company scenario"
                className="min-h-[260px] w-full resize-y rounded-lg border border-slate-300 bg-white p-4 font-mono text-sm leading-6 outline-none transition focus:border-cyan-600 focus:ring-2 focus:ring-cyan-100"
                value={scenario}
                onChange={(event) => setScenario(event.target.value)}
              />
              <fieldset>
                <legend className="mb-2 text-sm font-semibold">
                  Database state
                </legend>
                <div className="grid grid-cols-2 gap-2">
                  <ModeButton
                    active={mode === 'clean'}
                    icon={Eraser}
                    title="Clean run"
                    detail="Fresh isolated tenant"
                    onClick={() => setMode('clean')}
                  />
                  <ModeButton
                    active={mode === 'existing'}
                    icon={RotateCcw}
                    title="Existing state"
                    detail="Reuse sandbox tenant"
                    onClick={() => setMode('existing')}
                  />
                </div>
              </fieldset>
              <button
                className="flex h-11 w-full items-center justify-center rounded-lg bg-cyan-700 px-4 font-semibold text-white transition hover:bg-cyan-800 disabled:cursor-not-allowed disabled:opacity-60"
                disabled={running || !scenario.trim()}
                onClick={runScenario}
              >
                {running ? (
                  <>
                    <LoaderCircle className="mr-2 h-4 w-4 animate-spin" />
                    Running ER…
                  </>
                ) : (
                  <>
                    <Play className="mr-2 h-4 w-4 fill-current" />
                    Run scenario
                  </>
                )}
              </button>
              {error && (
                <div className="flex gap-2 rounded-lg border border-red-200 bg-red-50 p-3 text-sm text-red-800">
                  <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" />
                  {error}
                </div>
              )}
            </CardContent>
          </Card>

          <Card className="border-slate-200 shadow-none">
            <CardHeader className="pb-2">
              <CardTitle className="flex items-center gap-2 text-base">
                <History className="h-4 w-4" />
                Run history
              </CardTitle>
            </CardHeader>
            <CardContent className="space-y-2">
              {runs.length === 0 && (
                <p className="py-4 text-sm text-muted-foreground">
                  No workbench runs yet.
                </p>
              )}
              {runs.map((run) => (
                <button
                  className={`w-full rounded-lg border p-3 text-left transition ${selected?.run_id === run.run_id ? 'border-cyan-600 bg-cyan-50' : 'border-slate-200 bg-white hover:border-slate-300'}`}
                  key={run.run_id}
                  onClick={() => setSelected(run)}
                >
                  <div className="flex items-center justify-between gap-3">
                    <span className="text-sm font-semibold">
                      {run.state_mode === 'clean' ? 'Clean' : 'Existing state'}
                    </span>
                    <span className="text-xs text-slate-500">
                      {new Date(run.created_at).toLocaleTimeString()}
                    </span>
                  </div>
                  <div className="mt-1 truncate text-xs text-slate-500">
                    {run.summary.events} records · {run.summary.mentions}{' '}
                    mentions · {shortId(run.run_id)}
                  </div>
                </button>
              ))}
            </CardContent>
          </Card>
        </aside>

        <section className="min-w-0">
          {selected ? <RunResult run={selected} /> : <EmptyResult />}
        </section>
      </div>
    </main>
  );
}

function ModeButton({
  active,
  icon: Icon,
  title,
  detail,
  onClick,
}: {
  active: boolean;
  icon: typeof Eraser;
  title: string;
  detail: string;
  onClick: () => void;
}) {
  return (
    <button
      type="button"
      className={`rounded-lg border p-3 text-left transition ${active ? 'border-cyan-600 bg-cyan-50 ring-1 ring-cyan-600' : 'border-slate-200 bg-white hover:border-slate-300'}`}
      onClick={onClick}
    >
      <Icon
        className={`mb-2 h-4 w-4 ${active ? 'text-cyan-700' : 'text-slate-500'}`}
      />
      <span className="block text-sm font-semibold">{title}</span>
      <span className="mt-0.5 block text-xs text-slate-500">{detail}</span>
    </button>
  );
}

function RunResult({ run }: { run: RunReceipt }) {
  const result = run.runtime_summary ?? run.summary;
  const rows = run.resolution_rows ?? [];
  const resolutionRate =
    result.mentions === 0
      ? 0
      : Math.round((result.resolved_mentions / result.mentions) * 100);
  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <div className="flex items-center gap-2">
            <CheckCircle2 className="h-5 w-5 text-emerald-600" />
            <h1 className="text-2xl font-semibold">
              ER qualification complete
            </h1>
          </div>
          <p className="mt-1 text-sm text-slate-500">
            {run.state_mode === 'clean'
              ? 'Isolated clean tenant'
              : 'Persistent sandbox state'}{' '}
            · {shortId(run.tenant_id)} ·{' '}
            {new Date(run.created_at).toLocaleString()}
          </p>
        </div>
        <Badge variant="outline">
          {run.llm?.enabled
            ? `${run.llm.model_id} · ${run.llm.provider_calls} isolated calls`
            : 'Deterministic only'}
        </Badge>
      </div>
      <div className="grid grid-cols-2 gap-3 lg:grid-cols-5">
        {[
          ['Evidence', run.summary.events],
          ['Mentions', result.mentions],
          ['Resolved', result.resolved_mentions],
          ['Ambiguous', result.ambiguous_mentions],
          ['Canonical objects', result.canonical_objects],
          ['Provisional identities', result.provisional_identities],
          ['Promoted', result.promoted_provisional_identities],
          ['Open provisional', result.open_provisional_identities],
          ['LLM calls', run.llm?.provider_calls ?? run.summary.provider_calls],
          ['CSEP assessments', result.csep_assessments ?? 0],
          ['Resolution rate', `${resolutionRate}%`],
        ].map(([label, value]) => (
          <Card className="shadow-none" key={label}>
            <CardContent className="p-4">
              <div className="text-2xl font-semibold">{value}</div>
              <div className="mt-1 text-xs text-slate-500">{label}</div>
            </CardContent>
          </Card>
        ))}
      </div>
      <Card className="overflow-hidden border-0 bg-[#071624] text-white shadow-sm">
        <CardContent className="grid gap-6 p-5 md:grid-cols-[1.25fr_1fr]">
          <div>
            <div className="mb-2 flex justify-between text-xs text-slate-300">
              <span>Resolution coverage</span>
              <span>{resolutionRate}%</span>
            </div>
            <div className="h-3 overflow-hidden rounded-full bg-slate-700">
              <div
                className="h-full rounded-full bg-gradient-to-r from-cyan-400 to-emerald-400"
                style={{ width: `${resolutionRate}%` }}
              />
            </div>
            <p className="mt-3 text-sm text-slate-300">
              Every unresolved row remains explicit; Luna proposals never bypass
              deterministic span, kind, candidate, conflict, lineage, or
              predecessor checks.
            </p>
          </div>
          <div>
            <div className="mb-2 text-xs text-slate-300">
              Canonical categories
            </div>
            <div className="flex flex-wrap gap-2">
              {Object.entries(result.canonical_object_categories ?? {})
                .length === 0 ? (
                <span className="text-sm text-slate-400">
                  No canonical objects
                </span>
              ) : (
                Object.entries(result.canonical_object_categories).map(
                  ([kind, count]) => (
                    <Badge
                      className="border-cyan-300/20 bg-cyan-300/10 text-cyan-100"
                      key={kind}
                    >
                      {kind} · {count}
                    </Badge>
                  ),
                )
              )}
            </div>
          </div>
        </CardContent>
      </Card>
      <Tabs defaultValue="ledger" className="gap-5">
        <TabsList className="h-auto flex-wrap bg-slate-200/70">
          <TabsTrigger value="ledger">Resolution proof ledger</TabsTrigger>
          <TabsTrigger value="timeline">ER timeline</TabsTrigger>
          <TabsTrigger value="entities">Canonical database</TabsTrigger>
          <TabsTrigger value="input">Submitted text</TabsTrigger>
        </TabsList>
        <TabsContent value="ledger">
          <Card className="overflow-hidden shadow-none">
            <CardHeader>
              <CardTitle className="text-base">
                What was ingested, resolved, and retained as ambiguous
              </CardTitle>
              <p className="text-sm text-slate-500">
                Final state is read from canonical bindings, provisional
                decisions, ambiguity cases, and validated effects—not
                reconstructed from UI assumptions.
              </p>
            </CardHeader>
            <CardContent className="overflow-x-auto p-0">
              <table className="w-full min-w-[1050px] text-left text-sm">
                <thead className="border-y bg-slate-50 text-xs uppercase tracking-wide text-slate-500">
                  <tr>
                    <th className="p-3">Source</th>
                    <th className="p-3">Mention</th>
                    <th className="p-3">Kinds</th>
                    <th className="p-3">State</th>
                    <th className="p-3">Resolved / provisional target</th>
                    <th className="p-3">Proof</th>
                  </tr>
                </thead>
                <tbody>
                  {rows.map((row) => (
                    <tr className="border-b align-top" key={row.observation_id}>
                      <td className="p-3">
                        <div className="font-medium capitalize">
                          {row.source_type}
                        </div>
                        <code className="text-xs text-slate-400">
                          {row.source_item_key}
                        </code>
                      </td>
                      <td className="p-3 font-semibold">{row.mention_text}</td>
                      <td className="p-3 text-xs text-slate-500">
                        {row.candidate_kinds.join(', ')}
                      </td>
                      <td className="p-3">
                        <Badge
                          variant={
                            row.resolution_state === 'resolved'
                              ? 'default'
                              : 'secondary'
                          }
                        >
                          {row.resolution_state}
                        </Badge>
                      </td>
                      <td className="p-3">
                        <div className="font-medium">
                          {row.canonical_name ??
                            row.provisional_name ??
                            'No identity selected'}
                        </div>
                        <div className="text-xs text-slate-500">
                          {row.object_kind ??
                            row.provisional_status ??
                            'unbound'}
                        </div>
                      </td>
                      <td className="max-w-[360px] p-3 text-xs leading-5 text-slate-600">
                        {row.resolution_basis
                          ? `Binding basis: ${row.resolution_basis}. `
                          : ''}
                        {row.ambiguity_effect?.reason ??
                          (row.ambiguity_reasons?.length
                            ? `Ambiguity: ${row.ambiguity_reasons.join(', ')}. Candidates: ${row.ambiguity_candidates?.length ?? 0}.`
                            : row.provisional_identity_id
                              ? `Contained in provisional ${shortId(row.provisional_identity_id)}.`
                              : 'No qualified deterministic candidate.')}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </CardContent>
          </Card>
        </TabsContent>
        <TabsContent value="timeline" className="space-y-4">
          {run.steps.map((step) => (
            <StepCard key={step.sequence} step={step} />
          ))}
        </TabsContent>
        <TabsContent value="entities" className="grid gap-5 lg:grid-cols-2">
          <EntityList
            title="Canonical objects"
            rows={run.final_tables.objects.map((row) => ({
              name: row.canonical_name,
              meta: `${row.object_kind} · v${row.object_version}`,
              id: row.object_id,
            }))}
            empty="No canonical objects were created."
          />
          <EntityList
            title="Provisional identities and promotion proof"
            rows={run.final_tables.provisional_identities.map((row) => ({
              name: row.proposed_name,
              meta: `${row.candidate_kind} · ${row.status} · ${row.evidence_count ?? 0} evidence / ${row.source_instance_count ?? 0} sources${row.authorization_basis ? ` · ${row.authorization_basis}` : ''}`,
              id: row.canonical_object_id ?? row.provisional_identity_id,
            }))}
            empty="No provisional identities were created."
          />
          <EntityList
            title="Verified source references"
            rows={run.final_tables.source_references.map((row) => ({
              name: `${row.reference_namespace}:${row.reference_value}`,
              meta: row.source_instance_id,
              id: row.object_id,
            }))}
            empty="No native source references were found."
          />
        </TabsContent>
        <TabsContent value="input">
          <Card className="shadow-none">
            <CardHeader>
              <CardTitle className="text-base">
                Exact submitted scenario
              </CardTitle>
            </CardHeader>
            <CardContent>
              <pre className="whitespace-pre-wrap rounded-lg bg-slate-950 p-5 font-mono text-sm leading-6 text-slate-200">
                {run.scenario_text}
              </pre>
            </CardContent>
          </Card>
        </TabsContent>
      </Tabs>
    </div>
  );
}

function StepCard({ step }: { step: Step }) {
  return (
    <Card className="overflow-hidden border-slate-200 shadow-none">
      <CardHeader className="border-b bg-white pb-4">
        <div className="flex items-center gap-3">
          <span className={`source-dot source-${step.source_type}`}>
            {step.sequence}
          </span>
          <div>
            <CardTitle className="text-base capitalize">
              {step.source_type}
            </CardTitle>
            <div className="text-xs text-slate-500">
              {step.source_instance} · {Math.round(step.elapsed_ms)} ms
            </div>
          </div>
        </div>
        <p className="mt-2 font-mono text-sm text-slate-700">{step.content}</p>
      </CardHeader>
      <CardContent className="p-4">
        {step.outcomes.length === 0 ? (
          <p className="text-sm text-slate-500">
            No entity mentions extracted.
          </p>
        ) : (
          <div className="space-y-2">
            {step.outcomes.map((outcome, index) => (
              <div
                className="grid gap-3 rounded-lg border border-slate-200 p-3 sm:grid-cols-[1fr_auto_130px] sm:items-center"
                key={`${outcome.mention}-${index}`}
              >
                <div>
                  <div className="font-semibold">“{outcome.mention}”</div>
                  <div className="text-xs text-slate-500">
                    {outcome.extraction_method} ·{' '}
                    {outcome.candidate_kinds.join(', ')}
                  </div>
                </div>
                <Badge
                  variant={
                    outcome.resolution_state === 'resolved'
                      ? 'default'
                      : 'secondary'
                  }
                >
                  {outcome.disposition.replaceAll('_', ' ')}
                </Badge>
                <code className="text-xs text-slate-500">
                  {shortId(
                    outcome.object_ids[0] ??
                      outcome.provisional_identity_id ??
                      'unbound',
                  )}
                </code>
              </div>
            ))}
          </div>
        )}
      </CardContent>
    </Card>
  );
}

function EntityList({
  title,
  rows,
  empty,
}: {
  title: string;
  rows: { name: string; meta: string; id: string }[];
  empty: string;
}) {
  return (
    <Card className="shadow-none">
      <CardHeader>
        <CardTitle className="text-base">{title}</CardTitle>
      </CardHeader>
      <CardContent className="space-y-2">
        {rows.length === 0 ? (
          <p className="text-sm text-muted-foreground">{empty}</p>
        ) : (
          rows.map((row, index) => (
            <div
              className="flex items-center justify-between gap-4 rounded-lg border p-3"
              key={`${row.id}-${index}`}
            >
              <div>
                <div className="font-medium">{row.name}</div>
                <div className="text-xs text-slate-500">{row.meta}</div>
              </div>
              <code className="text-xs text-slate-500">{shortId(row.id)}</code>
            </div>
          ))
        )}
      </CardContent>
    </Card>
  );
}

function EmptyResult() {
  return (
    <div className="flex min-h-[620px] items-center justify-center rounded-xl border border-dashed border-slate-300 bg-white">
      <div className="max-w-sm p-8 text-center">
        <Play className="mx-auto h-9 w-9 text-cyan-700" />
        <h1 className="mt-4 text-xl font-semibold">Run a company scenario</h1>
        <p className="mt-2 text-sm leading-6 text-slate-500">
          Paste source-labelled evidence, choose the database state, and the
          real ER subsystem will produce a step-by-step result here.
        </p>
      </div>
    </div>
  );
}

function shortId(value: string) {
  return value.replace(/^(obj|erp|ev)_/, '').slice(-12);
}
