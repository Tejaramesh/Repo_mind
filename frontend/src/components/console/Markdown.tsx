import type { ComponentPropsWithoutRef, ReactElement, ReactNode } from "react";
import ReactMarkdown, { type Components } from "react-markdown";
import rehypeHighlight from "rehype-highlight";
import remarkGfm from "remark-gfm";
import "highlight.js/styles/github-dark.css";

import { CodeBlock } from "./CodeBlock";

/** Reads the language from the <code className="language-xyz"> child that rehype-highlight adds. */
function languageOf(children: ReactNode): string | undefined {
  const child = Array.isArray(children) ? children[0] : children;
  if (child && typeof child === "object" && "props" in child) {
    const className = String((child as ReactElement<{ className?: string }>).props.className ?? "");
    return /language-([\w+#.-]+)/.exec(className)?.[1];
  }
  return undefined;
}

const components: Components = {
  pre({ children }: ComponentPropsWithoutRef<"pre">) {
    return <CodeBlock language={languageOf(children)}>{children}</CodeBlock>;
  },
  a({ href, children }: ComponentPropsWithoutRef<"a">) {
    // Links from model output open in a new tab without giving the target page access to this one.
    return (
      <a href={href} target="_blank" rel="noopener noreferrer" className="text-accent-text underline underline-offset-2 hover:text-accent-text">
        {children}
      </a>
    );
  },
  blockquote({ children }: ComponentPropsWithoutRef<"blockquote">) {
    return <blockquote className="border-l-2 border-accent/40 pl-4 italic text-ink-2">{children}</blockquote>;
  },
  table({ children }: ComponentPropsWithoutRef<"table">) {
    // Wide tables scroll sideways inside the message instead of breaking the layout.
    return (
      <div className="my-3 overflow-x-auto rounded-lg border border-line">
        <table className="w-full border-collapse text-left text-sm">{children}</table>
      </div>
    );
  },
  th({ children }: ComponentPropsWithoutRef<"th">) {
    return <th className="border-b border-line bg-subtle px-3 py-2 font-semibold text-ink-2">{children}</th>;
  },
  td({ children }: ComponentPropsWithoutRef<"td">) {
    return <td className="border-b border-line px-3 py-2 text-ink-2">{children}</td>;
  },
};

/** Renders model or repository text as formatted content: headings, lists, tables, quotes, and code. */
export function Markdown({ text }: { text: string }) {
  return (
    <div className="markdown space-y-3 text-sm leading-relaxed text-ink">
      <ReactMarkdown remarkPlugins={[remarkGfm]} rehypePlugins={[rehypeHighlight]} components={components}>
        {text}
      </ReactMarkdown>
    </div>
  );
}
