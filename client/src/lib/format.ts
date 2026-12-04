/** Small text helpers. */
import { clsx, type ClassValue } from "clsx";
import { twMerge } from "tailwind-merge";

/** Join class names. Later Tailwind classes win over earlier ones. */
export function cn(...classes: ClassValue[]): string {
  return twMerge(clsx(classes));
}

export const TYPE_NAMES: Record<string, string> = {
  technical: "Technical",
  hr: "HR",
  mixed: "Mixed",
  project_deep_dive: "Project deep-dive",
};

export const ROLE_NAMES: Record<string, string> = {
  sde: "Software engineer",
  backend: "Backend developer",
  frontend: "Frontend developer",
  data_analyst: "Data analyst",
  ml_engineer: "ML engineer",
};

const TOPIC_NAMES: Record<string, string> = {
  dsa: "Data structures and algorithms",
  dbms: "Databases",
  os: "Operating systems",
  cn: "Computer networks",
  oop: "Object-oriented programming",
  python: "Python",
  javascript_web: "JavaScript and web",
  ml_basics: "Machine learning basics",
  system_design: "System design",
  hr: "HR and behavioural",
  project: "Your projects",
};

/** Topics with notes, questions and quizzes. */
export const TOPICS = Object.keys(TOPIC_NAMES).filter((topic) => topic !== "project");

export function topicName(topic: string): string {
  return TOPIC_NAMES[topic] ?? topic;
}

const date = new Intl.DateTimeFormat("en-IN", { day: "numeric", month: "short", year: "numeric" });

export function formatDate(iso: string): string {
  return date.format(localTime(iso));
}

const day = new Intl.DateTimeFormat("en-IN", { day: "numeric", month: "short" });

export function formatDay(iso: string): string {
  return day.format(localTime(iso));
}

/** JavaScript reads "2026-12-04" as midnight in London, which is still 3 December in New York. */
function localTime(iso: string): Date {
  return new Date(iso.length === 10 ? `${iso}T00:00` : iso);
}

export function formatSeconds(total: number): string {
  return `${Math.floor(total / 60)}:${String(total % 60).padStart(2, "0")}`;
}

/** Colour of a score from 0 to 100. The limits are those of the report (services/reports.py). */
export function scoreTone(score: number): "good" | "fair" | "weak" {
  return score >= 70 ? "good" : score >= 60 ? "fair" : "weak";
}

/** "dbms.md#Indexes" -> "Databases: Indexes" */
export function sourceName(source: string): string {
  const [file = "", heading = ""] = source.split("#");
  return `${topicName(file.replace(/\.md$/, ""))}: ${heading}`;
}
