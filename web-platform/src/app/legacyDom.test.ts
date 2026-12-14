import { expect, test } from "vitest";
import { queryAll } from "./legacyDom";

test("只给当前容器绑定事件，缺失的容器不会退回全页", () => {
  document.body.innerHTML = "<button>外部</button><section><button>内部</button></section>";
  try {
    const panel = document.querySelector("section");
    const inside = queryAll("button", panel);
    expect(inside.map((node) => node.textContent)).toEqual(["内部"]);
    expect(queryAll("button", null)).toHaveLength(0);
    expect(queryAll("button")).toHaveLength(2);
  } finally {
    document.body.replaceChildren();
  }
});
