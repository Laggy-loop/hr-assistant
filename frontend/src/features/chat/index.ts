/**
 * Chat (F1) feature — registration entry consumed by the app shell
 * (PLATFORM-STANDARDS §2.1 frontend mirror).
 */

import type { ReactElement } from "react";
import type { Meta } from "../../shared/api/client";
import ChatPage from "./ChatPage";

export default {
  id: "chat",
  flag: "qa",
  navItem: "chat.nav",
  routePath: "/",
  requiredPermission: null,
  Component: ChatPage,
} satisfies {
  id: string;
  flag: string;
  navItem: string;
  routePath: string;
  requiredPermission: string | null;
  Component: () => ReactElement;
};

export function isEnabled(meta: Meta | null): boolean {
  return meta?.enabled_features.includes("qa") ?? false;
}
