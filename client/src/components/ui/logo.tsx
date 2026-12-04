export function Logo() {
  return (
    <span className="flex items-center gap-2 text-[17px] font-semibold tracking-tight">
      <svg viewBox="0 0 32 32" className="size-7 shrink-0" aria-hidden>
        <rect width="32" height="32" rx="8" className="fill-accent" />
        <path
          d="M6.5 15.2 25.2 7.1c.5-.2 1 .3.8.8l-6.6 16.8c-.2.6-1 .6-1.3.1l-3.5-6.4-7.9-2.1c-.6-.1-.7-.9-.2-1.1Z"
          fill="#fff"
        />
        <path
          d="m14.6 18.4 5.6-5.3"
          className="stroke-accent"
          strokeWidth="1.6"
          strokeLinecap="round"
        />
      </svg>
      PrepPilot
    </span>
  );
}
