import type { ApiClient } from "../client";

export type SystemItem = {
  code: string;
  name: string;
  category: string;
  path: string;
  enabled: boolean;
  description: string;
};

export type AccessRole = {
  name: string;
  permissions: string[];
  scope: "ORGANIZATION" | "DEPARTMENT" | "SELF" | "DENY";
  editable: boolean;
  revision: number;
};

export type PermissionItem = {
  code: string;
  description: string;
  assignable: boolean;
};

export type AccessMatrix = {
  roles: AccessRole[];
  permissions: PermissionItem[];
};

export type SystemWorkspace = {
  work_items: {
    id: number | string;
    title: string;
    status: string;
    description: string;
  }[];
  projects: { id: number | string; name: string; description: string }[];
  knowledge: { id: number | string; title: string; type: string }[];
  actions?: { label: string; path: string }[];
};

export type SystemsAccessService = {
  listSystems(): Promise<{ items: SystemItem[] }>;
  manageSystems(): Promise<{ items: SystemItem[] }>;
  openSystem(code: string): Promise<SystemItem>;
  getSystemWorkspace(code: string): Promise<SystemWorkspace>;
  updateSystem(code: string, enabled: boolean): Promise<SystemItem>;
  getAccessMatrix(): Promise<AccessMatrix>;
  updateRole(
    name: string,
    update: {
      permissions: string[];
      scope: AccessRole["scope"];
      revision: number;
    },
  ): Promise<AccessRole>;
};

export function createSystemsAccessService(
  client: ApiClient,
): SystemsAccessService {
  return {
    listSystems: () => client.request("/systems"),
    manageSystems: () => client.request("/systems/manage"),
    openSystem: (code) =>
      client.request(`/systems/${encodeURIComponent(code)}/open`, {
        method: "POST",
      }),
    getSystemWorkspace: (code) =>
      client.request(`/systems/${encodeURIComponent(code)}/workspace`),
    updateSystem: (code, enabled) =>
      client.request(`/systems/${encodeURIComponent(code)}`, {
        method: "PUT",
        body: { enabled },
      }),
    getAccessMatrix: () => client.request("/access/matrix"),
    updateRole: (name, update) =>
      client.request(`/access/matrix/${encodeURIComponent(name)}`, {
        method: "PUT",
        body: update,
      }),
  };
}
