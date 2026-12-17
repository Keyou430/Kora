// 只有省略范围时才允许全页查找，缺失的面板不能接管其他区域的事件。
export function queryAll(selector: string, scope: ParentNode | null = document) {
  return scope ? Array.from(scope.querySelectorAll(selector)) : [];
}
