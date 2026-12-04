import { FileText, MessagesSquare, Target } from "lucide-react";
import { Link } from "react-router";
import { Badge, Card } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { ScoreBar } from "@/components/ui/score";
import { useStartDemo } from "@/features/auth/queries";
import { useSignedIn } from "@/lib/auth";

const steps = [
  {
    icon: FileText,
    title: "Add your resume and the job",
    text: "See how well they fit, which skills are missing and what to prepare first.",
  },
  {
    icon: MessagesSquare,
    title: "Take the interview",
    text: "Questions come from your projects, the job and a reviewed question bank. Type or speak your answers. Shallow ones get a follow-up.",
  },
  {
    icon: Target,
    title: "Learn from the report",
    text: "Every answer gets a score, feedback and an ideal answer with the notes behind it.",
  },
];

const kinds = [
  [
    "Technical",
    "Data structures, databases, operating systems, networks and more, for five roles.",
  ],
  [
    "Project deep-dive",
    "Why this database? What breaks with ten times the users? Defend your own work.",
  ],
  ["HR", "Behavioural questions, scored on how well you tell situation, task, action and result."],
  ["Mixed", "A bit of everything, like a real first round."],
] as const;

export function Component() {
  const signedIn = useSignedIn();
  const demo = useStartDemo();
  return (
    <>
      <section className="mx-auto grid max-w-6xl items-center gap-12 px-4 pt-12 pb-20 sm:px-6 lg:grid-cols-[1.1fr_1fr] lg:pt-20">
        <div>
          <h1 className="text-4xl leading-[1.1] font-semibold tracking-tight sm:text-5xl">
            Your AI co-pilot for interview prep
          </h1>
          <p className="mt-5 max-w-xl text-lg leading-relaxed text-muted">
            Practise with an interviewer that has read your resume and the job description. It asks
            follow-ups, scores every answer and shows you what a strong one looks like.
          </p>
          <div className="mt-8 flex flex-wrap gap-3">
            {signedIn ? (
              <Button asChild size="lg">
                <Link to="/app">Continue practising</Link>
              </Button>
            ) : (
              <>
                <Button asChild size="lg">
                  <Link to="/register">Start your first interview</Link>
                </Button>
                <Button
                  size="lg"
                  variant="secondary"
                  loading={demo.isPending}
                  onClick={() => demo.mutate()}
                >
                  Try the demo
                </Button>
              </>
            )}
          </div>
          {!signedIn && (
            <p className="mt-3 text-sm text-muted">
              The demo needs no account and comes with sample data.
            </p>
          )}
        </div>
        <Example />
      </section>

      <section className="border-y bg-surface" aria-labelledby="how">
        <div className="mx-auto max-w-6xl px-4 py-16 sm:px-6">
          <h2 id="how" className="text-2xl font-semibold">
            How it works
          </h2>
          <ol className="mt-8 grid gap-8 md:grid-cols-3">
            {steps.map(({ icon: Icon, title, text }, index) => (
              <li key={title}>
                <Icon className="size-5 text-accent" aria-hidden />
                <h3 className="mt-3 font-medium">
                  {index + 1}. {title}
                </h3>
                <p className="mt-1 text-sm leading-relaxed text-muted">{text}</p>
              </li>
            ))}
          </ol>
        </div>
      </section>

      <section className="mx-auto max-w-6xl px-4 py-16 sm:px-6" aria-labelledby="kinds">
        <h2 id="kinds" className="text-2xl font-semibold">
          Pick the round you are worried about
        </h2>
        <dl className="mt-8 divide-y border-y">
          {kinds.map(([name, text]) => (
            <div key={name} className="grid gap-1 py-4 sm:grid-cols-[14rem_1fr]">
              <dt className="font-medium">{name}</dt>
              <dd className="text-muted">{text}</dd>
            </div>
          ))}
        </dl>
      </section>
    </>
  );
}

/** A short piece of an interview, so visitors see at once what they will get. */
function Example() {
  return (
    <Card aria-label="Example of an interview" className="space-y-4 shadow-xl shadow-foreground/5">
      <div className="flex items-center justify-between">
        <span className="text-sm font-medium">Question 3 of 8</span>
        <Badge>Example</Badge>
      </div>
      <p className="rounded-lg bg-surface p-4 text-sm leading-relaxed">
        In Campus Cart you added an index on the product name. What did it cost you?
      </p>
      <p className="ml-8 rounded-lg bg-accent-soft p-4 text-sm leading-relaxed">
        It made searching faster, and I think inserts got a little slower.
      </p>
      <div className="rounded-lg bg-surface p-4 text-sm leading-relaxed">
        <Badge tone="accent" className="mb-2">
          Follow-up
        </Badge>
        <p>Right. Why do inserts get slower, and how would you find out if it matters?</p>
      </div>
      <div className="grid gap-4 border-t pt-4 sm:grid-cols-2">
        <ScoreBar label="Correctness" value={8} max={10} />
        <ScoreBar label="Depth" value={4} max={10} />
      </div>
    </Card>
  );
}
