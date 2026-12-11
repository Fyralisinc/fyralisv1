import {
  useId,
  useRef,
  useState,
  type MouseEvent,
  type ReactNode,
  type Ref,
} from "react";
import { useQuery } from "@tanstack/react-query";
import { z } from "zod";
import { request } from "../api/client";
import {
  workspaceHref,
  workspaceWorkflowTitle,
  type WorkspaceLocation,
} from "../state/ui";
import { workflowWorkspaceKind } from "../api/workflowWorkspace";
import { ProductIcon } from "./ProductIcon";
import "../design/shaurya-workspace.css";

const indexSchema = z.object({
  workflows: z.array(
    z.object({
      kind: workflowWorkspaceKind,
      label: z.string(),
      status: z.enum(["available", "setup_required", "unavailable"]),
      setup_available: z.boolean(),
      management_delegation_available: z.boolean().optional(),
      subscriptions: z
        .array(z.object({ subscription_id: z.string() }))
        .optional(),
    }),
  ),
});

type WorkspaceIndex = z.infer<typeof indexSchema>;

export function canOpenWorkspaceEntry(
  workflow: z.infer<typeof indexSchema>["workflows"][number],
) {
  return (
    workflow.status === "available" ||
    workflow.setup_available ||
    (workflow.kind === "management" &&
      workflow.management_delegation_available === true)
  );
}

function openableWorkflows(index?: WorkspaceIndex) {
  return workflowWorkspaceKind.options.flatMap((kind) => {
    const entry = index?.workflows.find((row) => row.kind === kind);
    return entry && canOpenWorkspaceEntry(entry)
      ? [
          {
            ...entry,
            title: workspaceWorkflowTitle(
              kind,
              entry.management_delegation_available,
            ),
          },
        ]
      : [];
  });
}

export function useShauryaIndex(enabled: boolean, identity: string) {
  return useQuery({
    queryKey: ["shaurya-workspace-index", identity],
    enabled,
    retry: false,
    queryFn: async ({ signal }) =>
      indexSchema.parse(
        await request("/work/staff-cases/workspace", { signal }),
      ),
  });
}

function follow(event: MouseEvent<HTMLAnchorElement>, navigate: () => void) {
  if (
    event.button !== 0 ||
    event.metaKey ||
    event.ctrlKey ||
    event.shiftKey ||
    event.altKey
  )
    return;
  event.preventDefault();
  const menu = event.currentTarget.closest("details");
  if (menu) menu.open = false;
  navigate();
}

const workflowDetails = {
  collections: "Overdue invoices and payment promises",
  orders: "Dealer demand, credit clearance and delivery",
  lost_sales: "Sales declines and recovery",
  dispatch: "Shipped and accepted quantities",
  management: "Assignments and who needs to act",
  daily: "Stock movements and warehouse counts",
} satisfies Record<z.infer<typeof workflowWorkspaceKind>, string>;

export function ShauryaWorkflowDirectory({
  index,
  onNavigate,
  isHome,
}: {
  index: ReturnType<typeof useShauryaIndex>;
  onNavigate: (location: WorkspaceLocation) => void;
  isHome: boolean;
}) {
  const id = useId();
  const workflows = index.isSuccess ? openableWorkflows(index.data) : [];
  return (
    <section
      className="shaurya-workflow-directory"
      aria-labelledby={isHome ? undefined : id}
    >
      {!isHome && <h2 id={id}>Workflows</h2>}
      {index.isPending ? (
        <p role="status">Loading workflows…</p>
      ) : index.isError ? (
        <div role="alert">
          <p>Workflows could not be loaded.</p>
          <button
            type="button"
            onClick={() => void index.refetch()}
            disabled={index.isFetching}
          >
            Try again
          </button>
        </div>
      ) : workflows.length ? (
        <ul>
          {workflows.map(
            ({ kind, title, status, management_delegation_available }) => {
              const location: WorkspaceLocation = {
                section: "workflow",
                workflow: kind,
              };
              const detail =
                status === "setup_required"
                  ? "Ready to set up"
                  : kind === "management" &&
                      management_delegation_available === false
                    ? "Electricity use and production"
                    : workflowDetails[kind];
              return (
                <li key={kind}>
                  <a
                    href={workspaceHref(location)}
                    aria-label={title}
                    aria-describedby={`${id}-${kind}`}
                    onClick={(event) =>
                      follow(event, () => onNavigate(location))
                    }
                  >
                    <ProductIcon name={kind} />
                    <span>
                      <strong>{title}</strong>
                      <small id={`${id}-${kind}`}>{detail}</small>
                    </span>
                    <ProductIcon name="forward" size={16} />
                  </a>
                </li>
              );
            },
          )}
        </ul>
      ) : (
        <p role="status">No workflows are available for this account.</p>
      )}
    </section>
  );
}

function Link({
  location,
  current,
  onNavigate,
  children,
  icon,
  note,
  description,
}: {
  location: WorkspaceLocation;
  current?: boolean;
  onNavigate: (location: WorkspaceLocation) => void;
  children: ReactNode;
  icon?: Parameters<typeof ProductIcon>[0]["name"];
  note?: ReactNode;
  description?: string;
}) {
  return (
    <a
      href={workspaceHref(location)}
      aria-current={current ? "page" : undefined}
      aria-label={
        description && typeof children === "string" ? children : undefined
      }
      aria-describedby={description}
      className={current ? "active" : undefined}
      onClick={(event) => follow(event, () => onNavigate(location))}
    >
      {icon && <ProductIcon name={icon} />}
      <span className="shaurya-nav-label">{children}</span>
      {note}
    </a>
  );
}

function NavigationMenu({
  label,
  children,
}: {
  label: string;
  children: ReactNode;
}) {
  return (
    <details
      className="shaurya-menu"
      onBlur={(event) => {
        if (
          event.relatedTarget &&
          !event.currentTarget.contains(event.relatedTarget)
        )
          event.currentTarget.open = false;
      }}
      onKeyDown={(event) => {
        if (event.key !== "Escape") return;
        event.preventDefault();
        event.currentTarget.open = false;
        event.currentTarget.querySelector("summary")?.focus();
      }}
    >
      <summary>{label}</summary>
      <div>{children}</div>
    </details>
  );
}

export function ShauryaNavigation({
  current,
  index,
  nativeLinks,
  onNavigate,
  onNewConversation,
  unread,
  navRef,
  workflowHome,
  morningBrief,
}: {
  current?: WorkspaceLocation;
  index?: WorkspaceIndex;
  nativeLinks: { section: WorkspaceLocation["section"]; label: string }[];
  onNavigate: (location: WorkspaceLocation) => void;
  onNewConversation?: () => void;
  unread?: number;
  navRef: Ref<HTMLElement>;
  workflowHome: boolean;
  morningBrief: boolean;
}) {
  const [filter, setFilter] = useState("");
  const [menuOpen, setMenuOpen] = useState(false);
  const [collapsed, setCollapsed] = useState(false);
  const id = useId();
  const menuToggle = useRef<HTMLButtonElement>(null);
  const workflows = openableWorkflows(index);
  const visibleWorkflows = workflows.filter(({ title }) =>
    title.toLowerCase().includes(filter.trim().toLowerCase()),
  );
  const navigate = (location: WorkspaceLocation) => {
    setMenuOpen(false);
    onNavigate(location);
  };
  return (
    <nav
      className="shaurya-nav"
      aria-label="Main views"
      ref={navRef}
      data-collapsed={collapsed}
      onKeyDown={(event) => {
        if (event.key !== "Escape" || event.defaultPrevented || !menuOpen)
          return;
        event.preventDefault();
        setMenuOpen(false);
        menuToggle.current?.focus();
      }}
    >
      <button
        ref={menuToggle}
        type="button"
        className="shaurya-nav-toggle"
        aria-label="Workspace menu"
        aria-expanded={menuOpen}
        aria-controls={id}
        onClick={() => setMenuOpen((open) => !open)}
      >
        <ProductIcon name="menu" /> Workspace
      </button>
      <button
        type="button"
        className="shaurya-sidebar-toggle"
        aria-label={collapsed ? "Expand sidebar" : "Collapse sidebar"}
        aria-expanded={!collapsed}
        aria-controls={id}
        onClick={() => setCollapsed((current) => !current)}
      >
        <ProductIcon name={collapsed ? "forward" : "back"} />
      </button>
      <div className="shaurya-nav-items" id={id} data-open={menuOpen}>
        {morningBrief && (
          <Link
            location={{ section: "brief" }}
            icon="document"
            current={current?.section === "brief"}
            onNavigate={navigate}
          >
            Today
          </Link>
        )}
        {onNewConversation && (
          <button
            type="button"
            className="shaurya-nav-new"
            onClick={() => {
              setMenuOpen(false);
              onNewConversation();
            }}
          >
            <ProductIcon name="plus" />
            <span className="shaurya-nav-label">New conversation</span>
          </button>
        )}
        <Link
          location={{ section: "ask" }}
          icon={workflowHome ? "updates" : "chat"}
          current={current?.section === "ask"}
          onNavigate={navigate}
        >
          {workflowHome ? "Workflows" : "Ask"}
        </Link>
        <Link
          location={{ section: "alerts" }}
          icon="inbox"
          current={current?.section === "alerts"}
          description={unread ? `${id}-unread` : undefined}
          note={
            unread ? (
              <>
                <span className="shaurya-unread" aria-hidden="true">
                  {unread}
                </span>
                <span
                  id={`${id}-unread`}
                  className="shaurya-sr-only"
                >{`${unread} unread`}</span>
              </>
            ) : undefined
          }
          onNavigate={navigate}
        >
          Needs my attention
        </Link>
        {workflows.length > 0 && (
          <section className="shaurya-nav-workflows" aria-label="Workflows">
            <label htmlFor={`${id}-filter`}>Workflows</label>
            <input
              id={`${id}-filter`}
              type="search"
              placeholder="Filter workflows"
              aria-label="Filter workflows"
              value={filter}
              onChange={(event) => setFilter(event.currentTarget.value)}
            />
            {visibleWorkflows.map(({ kind, title }) => (
              <Link
                key={kind}
                location={{ section: "workflow", workflow: kind }}
                icon={kind}
                current={
                  current?.section === "workflow" && current.workflow === kind
                }
                onNavigate={navigate}
              >
                {title}
              </Link>
            ))}
            {!visibleWorkflows.length && <p>No matching workflows</p>}
          </section>
        )}
        <NavigationMenu label="Company workspace">
          {nativeLinks.map(({ section, label }) => (
            <Link
              key={section}
              location={{ section }}
              current={current?.section === section}
              onNavigate={navigate}
            >
              {label}
            </Link>
          ))}
        </NavigationMenu>
      </div>
    </nav>
  );
}
