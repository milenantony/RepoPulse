"use client";

import { createContext, useContext, useEffect, useRef, useState } from "react";
import Link from "next/link";
import { usePathname } from "next/navigation";

export function Navigation() {
  const path = usePathname().replace(/\/$/, "") || "/";
  const nav = useRef(null);
  useEffect(() => {
    const header = nav.current.closest("header");
    const update = () => header.toggleAttribute("data-scrolled", window.scrollY > 24);
    update();
    window.addEventListener("scroll", update, { passive: true });
    return () => window.removeEventListener("scroll", update);
  }, [path]);
  return (
    <nav ref={nav} aria-label="Main navigation" className="site-nav">
      <Link href="/" aria-current={path === "/" ? "page" : undefined}>Home</Link>
      <Link href="/how-it-works" aria-current={path === "/how-it-works" ? "page" : undefined}>How It Works</Link>
      <Link href="/scoring" aria-current={path === "/scoring" ? "page" : undefined}>Scoring</Link>
      <Link href="/workspace/" aria-current={path.startsWith("/workspace") ? "page" : undefined}>Workspace</Link>
    </nav>
  );
}

const WorkspaceSession = createContext(null);

export function SessionProvider({ children }) {
  const [session, setSession] = useState(null);
  useEffect(() => {
    const controller = new AbortController();
    fetch("/api/workspace-session/", { signal: controller.signal, cache: "no-store" })
      .then((response) => response.ok ? response.json() : { error: true })
      .then(setSession)
      .catch(() => { if (!controller.signal.aborted) setSession({ error: true }); });
    return () => controller.abort();
  }, []);

  return <WorkspaceSession.Provider value={session}>{children}</WorkspaceSession.Provider>;
}

export function useWorkspaceSession() {
  return useContext(WorkspaceSession);
}

export function Account() {
  const session = useContext(WorkspaceSession);
  if (!session) return <span className="account-control account-placeholder" aria-hidden="true" />;
  return session?.authenticated ? (
    <form action="/sign-out/" method="post" className="account-control">
      <input type="hidden" name="csrfmiddlewaretoken" value={session.csrfToken} />
      <button type="submit">Sign out</button>
    </form>
  ) : <a className="account-control" href="/sign-in/?next=/workspace/">Sign in</a>;
}

export function FooterActions() {
  const session = useContext(WorkspaceSession);
  return (
    <nav aria-label="Workspace links">
      <h2>Workspace</h2>
      <a href="/workspace/">Open workspace</a>
      {session?.authenticated === false && <>
        <Link href="/guest">Try a guest analysis</Link>
        <a href="/register/">Create an account</a>
      </>}
    </nav>
  );
}

export function HeroScene() {
  const scene = useRef(null);
  useEffect(() => {
    const media = window.matchMedia("(prefers-reduced-motion: reduce)");
    const element = scene.current;
    const hero = element.closest("section");
    let frame = 0;
    let x = 0;
    let y = 0;
    const draw = () => {
      frame = 0;
      const progress = Math.min(Math.max(window.scrollY / hero.offsetHeight, 0), 1);
      element.style.setProperty("--tilt-x", `${media.matches ? 0 : y * 9}deg`);
      element.style.setProperty("--tilt-y", `${media.matches ? 0 : x * 13}deg`);
      element.style.setProperty("--drift", `${media.matches ? 0 : progress * 85}px`);
    };
    const schedule = () => { if (!frame) frame = requestAnimationFrame(draw); };
    const pointer = (event) => {
      const bounds = hero.getBoundingClientRect();
      x = (event.clientX - bounds.left) / bounds.width - .5;
      y = (event.clientY - bounds.top) / bounds.height - .5;
      schedule();
    };
    const reset = () => { x = 0; y = 0; schedule(); };
    hero.addEventListener("pointermove", pointer, { passive: true });
    hero.addEventListener("pointerleave", reset);
    window.addEventListener("scroll", schedule, { passive: true });
    media.addEventListener("change", schedule);
    return () => {
      hero.removeEventListener("pointermove", pointer);
      hero.removeEventListener("pointerleave", reset);
      window.removeEventListener("scroll", schedule);
      media.removeEventListener("change", schedule);
      cancelAnimationFrame(frame);
    };
  }, []);

  return (
    <div ref={scene} className="hero-scene" aria-hidden="true">
      <picture className="hero-picture">
        <source media="(min-width: 1680px)" srcSet="/art/home-hero-4k.webp" />
        <img src="/art/home-hero.webp" width={1680} height={945} alt="" fetchPriority="high" />
      </picture>
      <div className="orbital-frame">
        <div className="orbital orbital-front" /><div className="orbital orbital-back" />
        <div className="orbital orbital-cross" />
      </div>
    </div>
  );
}

export function Reveal({ children, className = "" }) {
  const container = useRef(null);
  useEffect(() => {
    const element = container.current;
    if (!("IntersectionObserver" in window)) return;
    const observer = new IntersectionObserver(([entry]) => {
      if (entry.isIntersecting) {
        element.classList.add("revealed");
        observer.disconnect();
      }
    }, { threshold: .16 });
    observer.observe(element);
    return () => observer.disconnect();
  }, []);
  return <div ref={container} className={`reveal ${className}`}>{children}</div>;
}
