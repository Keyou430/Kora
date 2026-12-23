const paths: Record<string, string> = {
  leave: "M4 5h16v16H4zM8 3v4M16 3v4M4 10h16M9 15l2 2 4-4",
  expense: "M5 21V3l3 2 4-2 4 2 3-2v18l-3-2-4 2-4-2zM9 9l3 3 3-3M9 13h6M12 12v4",
  attendance: "M21 12a9 9 0 1 1-18 0 9 9 0 1 1 18 0M12 7v5l3 2",
  certificate: "M18 10V3H6v18h7M9 7h6M9 11h4M21 16a3 3 0 1 1-6 0 3 3 0 1 1 6 0M16 19v3l2-1 2 1v-3",
  repair: "M14 4a6 6 0 0 0-3 7L3 19l2 2 8-8a6 6 0 0 0 7-7l-4 4-3-3 4-4z",
  asset: "M3 7l9-5 9 5v10l-9 5-9-5zM3 7l9 5 9-5M12 12v10M8 5l9 5",
  seal: "M5 18h14v-3l-5-3 1-6a3 3 0 0 0-6 0l1 6-5 3zM5 21h14",
  search: "M17 10a7 7 0 1 1-14 0 7 7 0 1 1 14 0M15 15l6 6",
  logout: "M10 4H4v16h6M10 12h11M17 8l4 4-4 4",
  plus: "M12 5v14M5 12h14",
  close: "M6 6l12 12M6 18 18 6",
  more: "M4 6h16M4 12h16M4 18h16",
  arrow: "M5 12h14M14 7l5 5-5 5",
  notice: "M3 9v6h5l12 4V5L8 9zM8 9v6M5 15l2 5h3l-2-5",
  done: "M21 12a9 9 0 1 1-18 0 9 9 0 1 1 18 0M8 12l3 3 5-6",
  collapse: "M3 4h18v16H3zM9 4v16M16 9l-3 3 3 3",
  expand: "M3 4h18v16H3zM9 4v16M14 9l3 3-3 3",
  portal:"M3 3h7v7H3zM14 3h7v7h-7zM3 14h7v7H3zM14 14h7v7h-7z",
  inbox:"M20 12v8H4V4h12M8 10l4 4 10-11",
  office:"M5 3h10l4 4v14H5zM9 11h6M9 15h5M14 3v5h5",
  messages:"M3 4h18v13H9l-6 4zM8 9h8M8 13h5",
  services:"M5 3h15v18H5zM9 3v18M13 8h4M13 12h4",
  projects:"M3 6h7l2 2h9v12H3zM7 14h10",
  calendar:"M4 5h16v16H4zM4 10h16M8 3v4M16 3v4M8 14h3",
  library:"M12 6Q7 3 2 5v14q5-2 10 1 5-3 10-1V5q-5-2-10 1v14",
  chat:"M3 4h18v13H9l-6 4zM7 9h10M7 13h6",
  assistant:"M10 3l2.2 6.8L19 12l-6.8 2.2L10 21l-2.2-6.8L1 12l6.8-2.2zM19 2v6M16 5h6",
  systems:"M3 3h7v7H3zM14 3h7v7h-7zM3 14h7v7H3zM14 17h7M17.5 14v7",
  access:"M12 2l8 3v6q0 7-8 11-8-4-8-11V5zM8 12l3 3 5-6",
  insights:"M3 3v18h18M8 16v-5M13 16V5M18 16V8",
  users:"M15 8a4 4 0 1 1-8 0 4 4 0 1 1 8 0M4 21v-2a6 6 0 0 1 6-6h2a6 6 0 0 1 6 6v2M19 6v6M16 9h6",
  organization:"M9 3h6v5H9zM12 8v4M5 16v-4h14v4M2 16h6v5H2zM16 16h6v5h-6z"
};

export function OfficeIcon({ id }: Readonly<{ id: string }>) {
  return <svg width="18" height="18" aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinejoin="round" strokeLinecap="round"><path d={paths[id]}/></svg>
}
