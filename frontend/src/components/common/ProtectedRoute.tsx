import { ReactNode, useEffect, useRef } from "react";
import { useNavigate } from "@tanstack/react-router";
import { useAuth } from "@/hooks/useAuth";
import { storage, STORAGE_KEYS } from "@/utils/storage";

export function ProtectedRoute({ children }: { children: ReactNode }) {
  const { user, ready } = useAuth();
  const navigate = useNavigate();
  const hasRedirectedRef = useRef(false);

  const token = typeof window !== "undefined" ? storage.get<string | null>(STORAGE_KEYS.token, null) : null;
  const cachedUser = typeof window !== "undefined" ? storage.get(STORAGE_KEYS.currentUser, null) : null;
  const legacyToken =
    typeof window !== "undefined"
      ? window.localStorage.getItem("paye₹nt_token") ||
        window.localStorage.getItem("payernt_token") ||
        window.localStorage.getItem("payent:token") ||
        window.localStorage.getItem("payent_token") ||
        window.localStorage.getItem("payent_auth_token") ||
        window.localStorage.getItem("token")
      : null;
  const isAuthPresent = Boolean(user || token || cachedUser || legacyToken);

  useEffect(() => {
    if (ready && !isAuthPresent && !hasRedirectedRef.current) {
      hasRedirectedRef.current = true;
      const currentPath =
        typeof window !== "undefined" ? window.location.pathname : "";
      if (currentPath && currentPath !== "/login" && currentPath !== "/") {
        navigate({
          to: "/login",
          search: { redirect: currentPath + (window.location.search || "") } as any,
          replace: true,
        });
      } else {
        navigate({ to: "/login", replace: true });
      }
    }
  }, [ready, isAuthPresent, navigate]);

  // If user session exists, render children immediately
  if (isAuthPresent) {
    return <>{children}</>;
  }

  if (!ready) {
    return (
      <div className="flex min-h-[60vh] items-center justify-center">
        <div className="h-8 w-8 animate-spin rounded-full border-4 border-primary border-t-transparent" />
      </div>
    );
  }

  if (!isAuthPresent) {
    return null;
  }

  return <>{children}</>;
}
