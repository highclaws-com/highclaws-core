import type { FinishedRun, Reporter, RunEvent } from "e2e"

type Member = Extract<RunEvent, { type: "serial-group" }>["group"]["attempts"][number]["members"][number]

const RESULTS = {
  passed: "PASS",
  flaky: "FLAKY",
  failed: "FAIL",
  "timed-out": "FAIL",
  interrupted: "STOP",
  skipped: "SKIP"
}

function duration(ms: number): string {
  const seconds = Math.round(ms / 1000)
  if (seconds < 60) {
    return `${seconds}s`
  } else {
    return `${Math.floor(seconds / 60)}m ${seconds % 60}s`
  }
}

export function progress(): Reporter {
  const running = new Map<string, { component: string; title: string }>()
  const members = new Map<string, Member>()

  function write(text: string): void {
    process.stdout.write(`${text}\n`)
  }

  function line(at: string, component: string, text: string): void {
    write(`${new Date(at).toTimeString().slice(0, 8)}  ${component.padEnd(20)}  ${text}`)
  }

  function summary({ report: { run }, traces }: FinishedRun): void {
    const results = run.results.filter(({ skip }) => skip?.cause !== "filtered")
    const having = (...statuses: string[]) => results.filter(({ status }) => statuses.includes(status))
    const failed = having("failed", "timed-out")
    const skipped = having("skipped", "interrupted")

    write(
      `\n${having("passed", "flaky").length} passed, ${failed.length} failed, ` +
      `${skipped.length} skipped in ${duration(run.durationMs ?? 0)}`
    )
    for (const { id, testId, file, source, titlePath, status, attempts } of failed) {
      const error = (attempts.at(-1) ?? members.get(testId))?.error
      write(`\nFAIL  ${file}:${source?.line}  ${titlePath.join(" > ")}\n${error?.message ?? status}`)
      if (traces.has(id)) write(`trace: ${traces.get(id)}`)
    }
    const needed = skipped.flatMap(({ skip }) =>
      skip?.reason.match(/^needs (.*) in secrets\/tests\.yml$/)?.[1]!.split(", ") ?? [])
    if (needed.length > 0) {
      write(`\nSkipped tests need these entries in secrets/tests.yml:\n${[...new Set(needed)].join("\n")}`)
    }
  }

  return {
    name: "progress",
    interactive: true,
    onEvent(event) {
      switch (event.type) {
        case "setup":
          if (event.step.kind === "service" && event.state === "finished") {
            line(event.at, "setup", `${event.step.label} ready (${duration(event.durationMs)})`)
          }
          break
        case "collected": {
          const count = (disposition: string) =>
            event.tests.filter((test) => test.disposition === disposition).length
          line(event.at, "run", `${count("run")} tests to run, ${count("skip")} skipped`)
          break
        }
        case "test-started":
          running.set(event.testId, { component: event.file.split("/")[0]!, title: event.title })
          break
        case "step":
          if (event.progress.phase === "start" && event.progress.api === "test.step") {
            const { component, title } = running.get(event.testId)!
            line(event.at, component, `${title}: ${event.progress.label}`)
          }
          break
        case "serial-group":
          for (const { cutRetry, members: attempted } of event.group.attempts) {
            if (!cutRetry) attempted.forEach((member) => members.set(member.testId, member))
          }
          break
        case "test-finished": {
          const { test, status, skip, attempts } = event.result
          const last = attempts.at(-1) ?? members.get(test.id)
          const detail = status === "skipped"
            ? [skip?.reason]
            : [last && duration(last.durationMs), last?.error?.message.split("\n")[0]]
          if (skip?.cause !== "filtered") {
            line(
              event.at,
              test.file.split("/")[0]!,
              [`${test.title}: ${RESULTS[status]}`, ...detail.filter(Boolean)].join("  ")
            )
          }
          break
        }
        case "notice":
          if (["run", "collect"].includes(event.target)) line(event.at, "run", event.message)
          break
        case "output":
          process.stdout.write(event.text)
          break
        case "run-error":
          line(event.at, "run", `ERROR  ${event.error.message}`)
          break
        default:
      }
    },
    onSummary(_rows, run) {
      if (run.reportPath !== undefined) summary(run)
    }
  }
}
