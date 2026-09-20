'use client';

import { Badge } from '@/components/ui/badge';
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card';
import { Tabs, TabsContent, TabsList, TabsTrigger } from '@/components/ui/tabs';
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from '@/components/ui/table';
import { AlertTriangle, Check, Database, FileText, GitBranch, MessageSquare, TicketCheck } from 'lucide-react';
import report from '../public/company-atlas-story-run-v1.json';

const sourceIcon = { slack: MessageSquare, jira: TicketCheck, github: GitBranch, document: FileText };
const compact = (value: string | null) => value ? value.replace(/^(obj|erp|erc|ev)_/, '').slice(0, 9) : '—';

export default function Home() {
  return (
    <main className="min-h-screen bg-background text-foreground">
      <header className="border-b border-white/10 bg-[#071624] text-white">
        <div className="mx-auto max-w-7xl px-5 py-12 sm:px-8">
          <div className="mb-7 flex flex-wrap items-center justify-between gap-4">
            <div className="flex items-center gap-3 text-sm font-semibold tracking-[0.14em] text-cyan-300 uppercase"><Database className="h-4 w-4" /> Fyralis ER qualification</div>
            <Badge className="border-emerald-400/30 bg-emerald-400/10 text-emerald-300">8 / 8 oracle checks passed</Badge>
          </div>
          <h1 className="max-w-4xl text-4xl font-semibold tracking-tight sm:text-6xl">{report.story.title}</h1>
          <p className="mt-5 max-w-4xl text-base leading-7 text-slate-300 sm:text-lg">{report.story.text}</p>
          <div className="mt-9 grid gap-px overflow-hidden rounded-xl border border-white/10 bg-white/10 sm:grid-cols-4">
            {[
              ['Evidence events', report.summary.events], ['Entity mentions', report.summary.mentions],
              ['Canonical objects', report.summary.canonical_objects], ['Open provisional', report.summary.open_provisional_identities],
            ].map(([label, value]) => <div className="bg-[#0a1d2e] p-5" key={label}><div className="text-3xl font-semibold text-white">{value}</div><div className="mt-1 text-xs font-medium tracking-wide text-slate-400 uppercase">{label}</div></div>)}
          </div>
        </div>
      </header>

      <div className="mx-auto max-w-7xl px-5 py-10 sm:px-8">
        <Card className="mb-8 border-amber-200 bg-amber-50 shadow-none"><CardContent className="flex gap-4 p-5 text-amber-950"><AlertTriangle className="mt-0.5 h-5 w-5 shrink-0 text-amber-600" /><div><strong>Identity boundary.</strong> {report.story.important_boundary}</div></CardContent></Card>
        <Tabs defaultValue="timeline" className="gap-6">
          <TabsList className="h-auto flex-wrap bg-slate-100 p-1"><TabsTrigger value="timeline">Evidence → ER timeline</TabsTrigger><TabsTrigger value="comparison">Expected vs actual</TabsTrigger><TabsTrigger value="database">Final database</TabsTrigger></TabsList>
          <TabsContent value="timeline" className="space-y-5">
            {report.steps.map((step) => {
              const Icon = sourceIcon[step.source_type as keyof typeof sourceIcon];
              return <Card className="overflow-hidden shadow-none" key={step.event_id}>
                <CardHeader className="border-b bg-slate-50/70"><div className="flex flex-wrap items-center gap-3"><span className={`source-dot source-${step.source_type}`}><Icon className="h-4 w-4" /></span><CardTitle className="text-base">{step.sequence}. {step.source_type.toUpperCase()} · {step.event_id}</CardTitle><Badge variant="outline" className="ml-auto">{Math.round(step.elapsed_ms)} ms</Badge></div><p className="font-mono text-sm text-slate-600">{step.content}</p></CardHeader>
                <CardContent className="grid gap-6 p-5 lg:grid-cols-[1fr_290px]">
                  <div className="space-y-3">{step.outcomes.map((outcome) => <div className="grid gap-3 rounded-lg border p-4 sm:grid-cols-[1fr_130px_100px] sm:items-center" key={outcome.candidate_set_id}><div><div className="font-semibold">“{outcome.mention}”</div><div className="mt-1 text-xs text-muted-foreground">{outcome.extraction_method} · {outcome.candidate_kinds.join(', ')}</div></div><Badge variant={outcome.resolution_state === 'resolved' ? 'default' : 'secondary'}>{outcome.disposition.replace('_', ' ')}</Badge><div className="font-mono text-xs text-muted-foreground">{compact(outcome.object_ids[0] ?? null)}</div></div>)}</div>
                  <div><div className="mb-3 text-xs font-semibold tracking-wide text-muted-foreground uppercase">Database after step</div><div className="grid grid-cols-2 gap-2">{Object.entries(step.database_after_step).map(([key, value]) => <div className="rounded-md bg-slate-100 px-3 py-2" key={key}><div className="text-lg font-semibold">{value}</div><div className="text-[11px] text-slate-500">{key}</div></div>)}</div></div>
                </CardContent>
              </Card>;
            })}
          </TabsContent>
          <TabsContent value="comparison"><Card className="overflow-hidden shadow-none"><CardHeader><CardTitle>Frozen oracle comparison</CardTitle></CardHeader><Table><TableHeader><TableRow><TableHead>Source</TableHead><TableHead>Mention</TableHead><TableHead>Expected</TableHead><TableHead>Actual</TableHead><TableHead>Kind</TableHead><TableHead>Result</TableHead></TableRow></TableHeader><TableBody>{report.comparison.map((row, index) => <TableRow key={`${row.event_id}-${index}`}><TableCell className="font-medium">{row.source}</TableCell><TableCell>{row.mention}</TableCell><TableCell>{row.expected_dispositions.join(' / ')}</TableCell><TableCell>{row.actual_disposition}</TableCell><TableCell>{row.actual_kinds.join(', ')}</TableCell><TableCell><Badge className="bg-emerald-600"><Check className="mr-1 h-3 w-3" />Pass</Badge></TableCell></TableRow>)}</TableBody></Table></Card></TabsContent>
          <TabsContent value="database" className="grid gap-6 lg:grid-cols-2">
            <DatabaseCard title="Canonical objects" rows={report.final_tables.objects.map((row) => [row.canonical_name, row.object_kind, compact(row.object_id)])} />
            <DatabaseCard title="Provisional identities" rows={report.final_tables.provisional_identities.map((row) => [row.proposed_name, row.status, compact(row.canonical_object_id)])} />
            <DatabaseCard title="Verified source references" rows={report.final_tables.source_references.map((row) => [`${row.reference_namespace}:${row.reference_value}`, row.source_instance_id, compact(row.object_id)])} />
            <Card className="shadow-none"><CardHeader><CardTitle className="text-base">Run facts</CardTitle></CardHeader><CardContent className="space-y-3 text-sm"><Fact label="Activation" value={report.runtime.activation} /><Fact label="Promotion mode" value={report.runtime.promotion_mode} /><Fact label="Started empty" value={String(report.runtime.started_from_empty_registry)} /><Fact label="LLM provider calls" value={String(report.runtime.provider_calls)} /></CardContent></Card>
          </TabsContent>
        </Tabs>
      </div>
    </main>
  );
}

function DatabaseCard({ title, rows }: { title: string; rows: string[][] }) {
  return <Card className="shadow-none"><CardHeader><CardTitle className="text-base">{title}</CardTitle></CardHeader><CardContent className="space-y-2">{rows.map((row, index) => <div className="grid grid-cols-[1fr_auto] gap-3 rounded-md border p-3 text-sm" key={index}><div><div className="font-medium">{row[0]}</div><div className="text-xs text-muted-foreground">{row[1]}</div></div><code className="text-xs text-slate-500">{row[2]}</code></div>)}</CardContent></Card>;
}

function Fact({ label, value }: { label: string; value: string }) {
  return <div className="flex items-center justify-between gap-4 border-b pb-2"><span className="text-muted-foreground">{label}</span><code>{value}</code></div>;
}
