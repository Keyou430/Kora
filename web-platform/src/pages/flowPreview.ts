import { useRef } from "react";
import { errorStatus } from "./pageUtils";
import type { OfficeRequest, OfficeService } from "../api/services/officeService";

export const modeNames: Record<string, string> = {
  sequence: "顺序",
  all: "全员",
  any: "任一人",
  quorum: "按票数",
};

type Attempt = { row: OfficeRequest; token?: string; signature: string };

export function useRequestSubmission(service: OfficeService) {
  const uncertain = useRef<Attempt | null>(null);

  async function send(attempt: Attempt) {
    try {
      await service.submit(attempt.row, attempt.token);
      uncertain.current = null;
      return attempt.row.id;
    } catch (error) {
      const status = errorStatus(error);
      uncertain.current = !status || status >= 500 ? attempt : null;
      throw error;
    }
  }

  return async (submit: boolean, fields: unknown, save: () => Promise<OfficeRequest>) => {
    const signature = JSON.stringify(fields);
    const previous = uncertain.current;
    // 提交响应丢失时先核实原单。仅同版、未改动的草稿可重放上次确认的请求。
    if (previous) {
      const actual = await service.detail(previous.row.id);
      if (actual.status !== "draft") return actual.id;
      if (actual.version !== previous.row.version)
        throw Object.assign(new Error("草稿已被更新"), {status:409});
      if (submit && previous.signature === signature) return send(previous);
      uncertain.current = null;
    }
    const row = await save();
    if (!submit) return row.id;
    const preview = await service.route?.(row.id);
    if (preview?.route_token) {
      const path = preview.nodes.map((n,i) =>
        `${i+1}. ${n.name}（${modeNames[n.mode] ?? n.mode}）`).join("\n");
      if (!window.confirm("请核对本次办理流程\n" + path + "\n确认提交申请？")) return null;
    }
    return send({ row, token:preview?.route_token ?? undefined, signature });
  };
}
