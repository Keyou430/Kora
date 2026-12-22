import { installAppRuntime } from "./app/appRuntime";
import { installClientDiagnostics } from "./app/clientDiagnostics";
import { mountReactApp } from "./app/mountReactApp";

const root = document.getElementById("reactAppRoot");
if (!root) throw new Error("找不到工作台挂载节点");

// 所有页面共享同一份会话，深链接在登录后继续打开原页面。
const runtime = installAppRuntime(window);
installClientDiagnostics(runtime.auth);
mountReactApp(root);
