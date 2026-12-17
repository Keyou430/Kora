// APS 60b0347 • PortalPage.tsx 的视图映射，移除页面依赖，入口接受通用门户数据。
import {asObject, readArray, readString, readNumber} from "./pageUtils";
type PortalTodo = {
  completed: boolean;
  id: number;
  title: string;
};

type PortalLink = {
  id: string;
  title: string;
};

type PortalViewModel = {
  activities: string[];
  announcements: string[];
  collaborators: string[];
  companyName: string;
  currentUserName: string;
  departmentsCount: number;
  peopleCount: number;
  positionsCount: number;
  quickLinks: PortalLink[];
  slogan: string;
  todos: PortalTodo[];
};

function mapTodo(value: unknown, index: number): PortalTodo {
  const item = asObject(value);
  return {
    completed: item.completed === true || item.done === true,
    id: readNumber(item.id, index + 1),
    title: readString(item.title, readString(item.name, `待办 ${index + 1}`)),
  };
}

export function mapPortal(data: Record<string, unknown>): PortalViewModel {
  const company = asObject(data.company);
  const currentUser = asObject(data.currentUser);
  return {
    activities: readArray(data.activities)
      .slice(0, 5)
      .map((activity, index) => {
        const item = asObject(activity);
        return readString(item.title, readString(item.name, `动态 ${index + 1}`));
      }),
    announcements: readArray(data.announcements)
      .slice(0, 5)
      .map((announcement, index) => {
        const item = asObject(announcement);
        return readString(
          item.title,
          readString(item.name, `公告 ${index + 1}`),
        );
      }),
    collaborators: readArray(data.collaborators)
      .slice(0, 5)
      .map((collaborator, index) => {
        const item = asObject(collaborator);
        return readString(
          item.name,
          readString(item.username, `协作者 ${index + 1}`),
        );
      }),
    companyName: readString(company.name, "企业门户"),
    currentUserName: readString(
      currentUser.name,
      readString(currentUser.username, "当前用户"),
    ),
    departmentsCount: readArray(data.departments).length,
    peopleCount: readArray(data.people).length,
    positionsCount: readArray(data.positions).length,
    quickLinks: readArray(data.quickLinks)
      .slice(0, 6)
      .map((link, index) => {
        const item = asObject(link);
        return {
          id: readString(item.id, `quick-link-${index}`),
          title: readString(item.title, readString(item.name, `快捷入口 ${index + 1}`)),
        };
      }),
    slogan: readString(company.slogan, "Enterprise Workspace"),
    todos: readArray(data.todos).slice(0, 5).map((value, index) => mapTodo(value, index)),
  };
}
