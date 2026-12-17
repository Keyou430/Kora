import { useState } from "react";
import { templates } from "./businessTypes";
import { OfficeDialog } from "./officeUi";
import { OfficeIcon } from "./OfficeIcon";

const categories: Record<keyof typeof templates, string> = {
  leave: "日常办公", attendance: "日常办公", general: "日常办公",
  seal: "行政服务", repair: "行政服务", asset: "行政服务",
  expense: "财务采购", purchase: "财务采购",
  onboard: "人事管理", regularize: "人事管理", transfer: "人事管理", offboard: "人事管理", certificate: "人事管理",
  vacancy: "人才发展", candidate: "人才发展", training: "人才发展", care: "人才发展",
  supervision: "督办管理",
};
const groups = [...new Set(Object.values(categories))];

export function TemplateList() {
  const [query, setQuery] = useState("");
  const matches = (Object.keys(categories) as (keyof typeof templates)[]).filter(key =>
    (categories[key] + templates[key]).includes(query.trim())
  );
  return (
    <div className="hx-catalog">
      <label className="hx-filter"><OfficeIcon id="search"/>
        <input type="search" value={query} aria-label="搜索申请类型" placeholder="搜索申请名称或分类"
          onChange={event => setQuery(event.target.value)}/>
      </label>
      {!matches.length && <output>没有匹配的申请，请更换关键词。</output>}
      {groups.map(group => {
        const items = matches.filter(key => categories[key] === group);
        return items.length > 0 && (
          <section key={group}>
            <h3>{group}</h3>
            <div className="hx-templates">
              {items.map(key => <a key={key} href={"/office?new=" + key}>{templates[key]}<OfficeIcon id="arrow"/></a>)}
            </div>
          </section>
        );
      })}
    </div>
  );
}

export function ApplicationPicker({ onDismiss }: Readonly<{ onDismiss: () => void }>) {
  return <OfficeDialog title="发起申请" onDismiss={onDismiss}><TemplateList/></OfficeDialog>;
}
