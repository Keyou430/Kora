import { useCallback, useSyncExternalStore } from "react";
import type { AppRuntime } from "./appRuntime";
import { OfficeShell } from "./OfficeShell";
import { resolveRoute, officeRoutes } from "./routes";
import { HermesPage } from "../pages/HermesPage";
import { AcceptInvitation } from "../pages/AcceptInvitation";
import { InvitationsPage } from "../pages/InvitationsPage";
import { OrganizationPage } from "../pages/OrganizationPage";
import { PipelinePage } from "../pages/PipelinePage";
import { UsersPage } from "../pages/UsersPage";
import { ChatPage } from "../pages/ChatPage";
import { KnowledgePage } from "../pages/KnowledgePage";

export type AppProps = {
  pathname?: string;
  runtime?: AppRuntime;
};

function resolveRuntime(runtime?: AppRuntime): AppRuntime | null {
  if (runtime) return runtime;
  return typeof window === "undefined" ? null : window.__agentRuntime ?? null;
}

export function App({ pathname = "/", runtime }: AppProps) {
  const activeRoute = resolveRoute(pathname);
  const appRuntime = resolveRuntime(runtime);
  const authStore = appRuntime?.auth.store;
  const subscribe = useCallback(
    (listener: () => void) => authStore?.subscribe(listener) ?? (() => undefined),
    [authStore],
  );
  const getOrganizationId = useCallback(
    () => authStore?.getState().organizationId ?? null,
    [authStore],
  );
  const organizationId = useSyncExternalStore(
    subscribe,
    getOrganizationId,
    getOrganizationId,
  );

  const canWriteKnowledge = useSyncExternalStore(
    subscribe,
    () => authStore?.getState().user?.permissions?.includes("knowledge:write") ?? false,
    () => false,
  );

  if (pathname.replace(/\/+$/, "") === "/invitations/accept" && appRuntime) {
    return <AcceptInvitation runtime={appRuntime} />;
  }
  if (!activeRoute) {
    return (
      <main className="hx">
        <h1>页面不存在</h1>
        <a href="/portal">返回工作台</a>
      </main>
    );
  }

  const reviewId = activeRoute.id === "pipeline" && typeof window !== "undefined"
    ? new URLSearchParams(window.location.search).get("review")
    : null;
  const routeContent = (() => {
    if (!appRuntime) return <p role="alert">工作台初始化失败，请刷新页面。</p>;

    if (appRuntime.services.office && reviewId !== null) {
      return <OfficeShell runtime={appRuntime} route="inbox" reviewId={reviewId} />;
    }

    if (appRuntime.services.office && officeRoutes.has(activeRoute.id)) {
      return <OfficeShell runtime={appRuntime} route={activeRoute.id} />;
    }

    if (activeRoute.id === "chat") {
      return <ChatPage cache={appRuntime.auth.cache} organizationId={organizationId} pipeline={appRuntime.services.pipeline} service={appRuntime.services.chat} stream={appRuntime.services.chatStream} />;
    }

    if (activeRoute.id === "knowledge") {
      return <KnowledgePage canWrite={canWriteKnowledge} cache={appRuntime.auth.cache} organizationId={organizationId} service={appRuntime.services.knowledge} />;
    }

    if (activeRoute.id === "pipeline") {
      return (
        <PipelinePage
          cache={appRuntime.auth.cache}
          organizationId={organizationId}
          service={appRuntime.services.pipeline}
        />
      );
    }

    if (activeRoute.id === "hermes") {
      return (
        <HermesPage
          cache={appRuntime.auth.cache}
          organizationId={organizationId}
          service={appRuntime.services.hermes}
        />
      );
    }

    if (activeRoute.id === "organization") {
      return (
        <OrganizationPage
          cache={appRuntime.auth.cache}
          organizationId={organizationId}
          service={appRuntime.services.organization}
        />
      );
    }

    if (activeRoute.id === "users") {
      return (
        <UsersPage
          runtime={appRuntime}
          cache={appRuntime.auth.cache}
          organizationId={organizationId}
          service={appRuntime.services.users}
          role={authStore?.getState().user?.role}
          currentUserId={authStore?.getState().user?.id}
        />
      );
    }

    if (activeRoute.id === "invitations") {
      return (
        <InvitationsPage
          cache={appRuntime.auth.cache}
          organizationId={organizationId}
          service={appRuntime.services.invitations}
        />
      );
    }

    return <p role="alert">当前应用暂不可用。</p>;
  })();

  return (
    <div
      role="application"
      aria-label="衡序"
      data-entry="react-route-shell"
      data-active-route={activeRoute.id}
    >
      {appRuntime?.services.office && !officeRoutes.has(activeRoute.id) && reviewId === null ? (
        <OfficeShell runtime={appRuntime} route={activeRoute.id}>{routeContent}</OfficeShell>
      ) : routeContent}
    </div>
  );
}
