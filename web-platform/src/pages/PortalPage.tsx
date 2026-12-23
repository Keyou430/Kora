import { useCallback, useState } from "react";
import type { EnterprisePortalResponse, EnterpriseService } from "../api/services/enterpriseService";
import { asObject, readArray, readString } from "./pageUtils";
import type { OfficeService } from "../api/services/officeService";
import { InboxPage } from "./InboxPage";
import { OfficeIcon } from "./OfficeIcon";
import { ApplicationPicker } from "./ApplicationPicker";
import { Progress } from "./OfficeOverview";
import { useOfficeQuery } from "./officeHooks";
import { Feedback } from "./officeUi";

type PortalPageProps = {
  office: OfficeService;
  organizationId: number | null;
  service: EnterpriseService;
  showSystemsLink?: boolean;
  showAccessLink?: boolean;
};

type PortalLink = {
  id: string;
  title: string;
};

function announcements(data: EnterprisePortalResponse): PortalLink[] {
  return readArray(data.announcements)
    .slice(0, 5)
    .map((announcement, index) => {
      const item = asObject(announcement);
      const title = readString(item.title, readString(item.name, `公告 ${index + 1}`));
      const id = typeof item.id === "number" ? String(item.id) : readString(item.id).trim();
      return { id: id || `announcement-${index}`, title };
    });
}

export function PortalPage(props: PortalPageProps) {
  if (!props.organizationId) return <p role="alert">没有企业门户访问权限</p>;
  return <PilotHome key={props.organizationId} office={props.office} service={props.service} showSystemsLink={props.showSystemsLink} showAccessLink={props.showAccessLink} />;
}

const shortcuts = [
  ["attendance", "考勤打卡", "/services"],
  ["expense", "费用报销", "/office?new=expense"],
  ["certificate", "人事证明", "/office?new=certificate"],
  ["seal", "用印申请", "/office?new=seal"],
  ["repair", "设备报修", "/office?new=repair"],
  ["asset", "资产借用", "/office?new=asset"],
];
const views = { inbox: "待我处理", mine: "我发起的", handled: "已办理" };

function PilotHome({ office, service, showSystemsLink, showAccessLink }: Readonly<{
  office: OfficeService;
  service: EnterpriseService;
  showSystemsLink?: boolean;
  showAccessLink?: boolean;
}>) {
  const { value, error, reload } = useOfficeQuery(useCallback(async () => announcements(await service.getPortal()), [service]));
  const [view, setView] = useState<keyof typeof views>("inbox");
  const [creating, setCreating] = useState(false);
  const today = new Date();
  return (
    <div className="hx-home">
      <div className="hx-hero">
        <div>
          <h1>工作台</h1>
          <small><OfficeIcon id="calendar"/>{today.toLocaleDateString("zh-CN", { month: "long", day: "numeric" })}　{today.toLocaleDateString("zh-CN", { weekday: "long" })}</small>
        </div>
        <div className="hx-actions">
          <a href="/office?new=leave"><OfficeIcon id="leave"/>快速请假</a>
          <button className="hx-primary" aria-haspopup="dialog" onClick={() => setCreating(true)}>
            <OfficeIcon id="plus"/>发起申请
          </button>
        </div>
      </div>
      {creating && <ApplicationPicker onDismiss={() => setCreating(false)}/>}
      <div className="hx-columns">
        <section className="hx-card hx-queue" aria-label="个人事项">
          <fieldset className="hx-switch" aria-label="事项视图">
            {(Object.keys(views) as (keyof typeof views)[]).map(key =>
              <button key={key} aria-pressed={view === key} onClick={() => setView(key)}>{views[key]}</button>
            )}
          </fieldset>
          {view === "inbox"
            ? <InboxPage service={office} compact/>
            : <Progress key={view} service={office} scope={view}/>}
        </section>
        <aside className="hx-resources" aria-label="服务与公告">
          <section className="hx-services">
            <div className="hx-title"><h2>常用服务</h2><a href="/office?scope=new">全部申请 <OfficeIcon id="arrow"/></a></div>
            <div className="hx-quick">
              {shortcuts.map(([icon, name, href]) =>
                <a key={icon} href={href}><span data-icon={icon}><OfficeIcon id={icon}/></span>{name}</a>
              )}
            </div>
          </section>
          <section className="hx-announcements">
            <h2><OfficeIcon id="notice"/>企业公告</h2>
            {value ? <Announcements items={value}/> : <Feedback error={error} reload={reload}/>}
          </section>
          {(showSystemsLink || showAccessLink) && (
            <section className="hx-admin-links" aria-label="组织管理快捷入口">
              {showSystemsLink && <a href="/systems"><OfficeIcon id="systems"/>子系统入口</a>}
              {showAccessLink && <a href="/access"><OfficeIcon id="access"/>授权管理</a>}
            </section>
          )}
        </aside>
      </div>
    </div>
  );
}

function Announcements({ items }: Readonly<{ items: PortalLink[] }>) {
  if (!items.length) return <p>暂无公告</p>;
  return <ul>{items.map(item => <li key={item.id}>{item.title}</li>)}</ul>;
}
