import type { ApiClient } from "../client";

export type Supplier = { id: number; name: string; is_active: boolean; contact_name?: string | null; phone?: string | null; email?: string | null; address?: string | null };
export type StockLocation = { id: number; code: string; name: string; unit_id: number | null };
export type StockTransfer = { id: number; request_id: number; item?: string; unit?: string; source_location_id: number; target_location_id: number; quantity: number; reason: string; source_balance?: number; target_balance?: number; available?: number; at?: string };
export type BatchLocationStock = { location_id: number; code: string; name: string; available: number };
type Items<T> = { items: T[] };

export function createOfficeSupplyService(client: ApiClient) {
  const get = <T>(path: string) => client.request<T>("/office/supply" + path);
  const pending = new Map<string, string>();
  async function write<T>(path: string, body: Record<string, unknown>) {
    const signature = JSON.stringify([path, body]);
    const key = pending.get(signature) ?? Array.from(crypto.getRandomValues(new Uint32Array(4))).join("-");
    pending.set(signature, key);
    try {
      const value = await client.request<T>("/office/supply" + path, {
        method: "POST", body, headers: { "Idempotency-Key": key },
      });
      pending.delete(signature);
      window.dispatchEvent(new Event("office:changed"));
      return value;
    } catch (error) {
      if (error instanceof Error && "status" in error && Number(error.status) < 500) pending.delete(signature);
      throw error;
    }
  }
  return {
    suppliers: () => get<Items<Supplier>>("/suppliers"),
    addSupplier: (body: Record<string, unknown>) => write<Supplier>("/suppliers", body),
    locations: () => get<Items<StockLocation>>("/locations"),
    batchLocations: (request_id: number) => get<{ initialized: boolean; needs_return: boolean; return_to_location_id: number | null; unassigned_available: number; items: BatchLocationStock[] }>(`/batches/${request_id}/locations`),
    addLocation: (body: Record<string, unknown>) => write<StockLocation>("/locations", body),
    transfers: () => get<Items<StockTransfer>>("/transfers"),
    transfer: (body: Record<string, unknown>) => write<StockTransfer>("/transfers", body),
    linkPurchaseSupplier: (request_id: number, supplier_id: number) =>
      write<{ request_id: number; supplier_id: number; supplier: string }>("/purchases/supplier", { request_id, supplier_id }),
  };
}

export type OfficeSupplyService = ReturnType<typeof createOfficeSupplyService>;
