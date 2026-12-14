import type { OfficeRequest, OfficeService } from "../api/services/officeService";

export const modeNames: Record<string, string> = {
  sequence: "顺序",
  all: "全员",
  any: "任一人",
  quorum: "按票数",
};

export async function submitAfterPreview(service: OfficeService, row: OfficeRequest) {
  const preview = await service.route?.(row.id);
  if (preview?.route_token) {
    const path = preview.nodes
      .map((n, i) => `${i + 1}. ${n.name}（${modeNames[n.mode] ?? n.mode}）`)
      .join("\n");
    if (!window.confirm("请核对本次办理流程\n" + path + "\n确认提交申请？")) return false;
    await service.submit(row, preview.route_token);
  } else await service.submit(row);
  return true;
}
