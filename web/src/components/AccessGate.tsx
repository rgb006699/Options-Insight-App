"use client";

import { useEffect, useState, useSyncExternalStore } from "react";
import { useSWRConfig } from "swr";
import { AUTH_EVENT, getAccessCode, setAccessCode, slowRequests } from "@/lib/api";

/**
 * Asks for the hosted backend's access code when the API answers 401, and shows a hint while a
 * sleeping free-tier server wakes up. Locally (no ACCESS_CODE on the backend) neither ever appears.
 */
export default function AccessGate() {
  const { mutate } = useSWRConfig();
  const [open, setOpen] = useState(false);
  const [code, setCode] = useState("");
  const [hadCode, setHadCode] = useState(false);
  const slow = useSyncExternalStore(slowRequests.subscribe, slowRequests.get, slowRequests.getServer);

  useEffect(() => {
    const onAuth = () => {
      setHadCode(Boolean(getAccessCode()));
      setOpen(true);
    };
    window.addEventListener(AUTH_EVENT, onAuth);
    return () => window.removeEventListener(AUTH_EVENT, onAuth);
  }, []);

  const submit = (e: React.FormEvent) => {
    e.preventDefault();
    if (!code.trim()) return;
    setAccessCode(code);
    setOpen(false);
    setCode("");
    mutate(() => true); // refetch everything with the new code
  };

  return (
    <>
      {slow && !open && (
        <div className="fixed bottom-4 left-1/2 z-40 -translate-x-1/2 rounded-lg border border-line-strong bg-panel-2 px-4 py-2 text-[12px] text-fg-soft shadow-xl">
          <span className="mr-2 inline-block h-2 w-2 animate-pulse rounded-full bg-warn" />
          서버를 깨우는 중입니다 · 무료 서버는 쉬고 있다가 첫 요청에 30~60초 걸릴 수 있어요
        </div>
      )}
      {open && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/60 backdrop-blur-sm">
          <form onSubmit={submit} className="w-[360px] rounded-xl border border-line-strong bg-panel p-5 shadow-2xl">
            <h2 className="text-[15px] font-semibold">접근 코드</h2>
            <p className="mt-1.5 text-[12px] leading-relaxed text-fg-soft">
              {hadCode ? "저장된 코드가 맞지 않습니다. 다시 입력하세요." : "이 서버는 접근 코드가 필요합니다."}{" "}
              Render에 설정한 <code className="text-fg">ACCESS_CODE</code> 값을 입력하면 이 브라우저에 저장됩니다.
            </p>
            <input autoFocus type="password" value={code} onChange={(e) => setCode(e.target.value)}
              autoComplete="current-password" aria-label="접근 코드"
              className="mt-3 w-full rounded-md border border-line-strong bg-panel-2 px-3 py-2 text-[13px] outline-none focus:border-accent" />
            <div className="mt-4 flex justify-end">
              <button type="submit" disabled={!code.trim()}
                className="rounded-md bg-accent px-3 py-1.5 text-[12px] font-semibold text-bg disabled:opacity-40">
                확인
              </button>
            </div>
          </form>
        </div>
      )}
    </>
  );
}
