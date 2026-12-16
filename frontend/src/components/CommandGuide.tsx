// The command guide (what /ask and /impact do and what their output looks like). Shown by /help.

function GuideSection({
  title,
  example,
  children,
}: {
  title: string;
  example: string;
  children: React.ReactNode;
}) {
  return (
    <section className="panel space-y-2.5 p-4">
      <h3 className="font-mono text-sm text-accent-text">{title}</h3>
      <div className="space-y-2 text-sm leading-relaxed text-ink-2">{children}</div>
      <p className="font-mono text-xs text-ink-3">Example: {example}</p>
    </section>
  );
}

/** Which files /impact can analyse, and how strong the result is for each group. Mirrors the backend rules. */
function ImpactSupport() {
  return (
    <div className="space-y-3 text-sm">
      <div>
        <p className="font-medium text-success">Tracked by imports (exact)</p>
        <p className="text-ink-3">
          .py, .js, .ts, .java, .html, .htm, .css. Dependents come from import or link statements.
        </p>
      </div>
      <div>
        <p className="font-medium text-warning">Tracked by name (approximate)</p>
        <p className="text-ink-3">
          Other text files, such as .md, .json, .yml, .yaml, .xml, .properties, .jsx, .tsx, .toml, .gradle,
          and Dockerfile. A file counts as a dependent when its text contains this file&apos;s exact name.
        </p>
      </div>
      <div>
        <p className="font-medium text-danger">Not available</p>
        <p className="text-ink-3">
          Images, media, documents, archives, compiled files, fonts, lockfiles, files over 500 KB, and files
          the secret scanner flagged. These are not indexed, so impact returns &quot;not in the index.&quot;
        </p>
      </div>
    </div>
  );
}

/** What each command does and what its output looks like. Shown beside the console. */
export function CommandGuide() {
  return (
    <div className="space-y-3">
      <h2 className="eyebrow">How to use the commands</h2>

      <GuideSection title="/ask <question>" example="/ask how is the config loaded?">
        <p>
          Searches this repository&apos;s indexed code for the parts that match your question, then writes
          an answer from only those parts.
        </p>
        <p>
          <span className="text-ink">Output:</span> the answer with a high or low confidence badge,
          then a Sources list with each file and its line numbers.
        </p>
        <p>
          If the code does not contain an answer, the reply says there is not enough information in this
          repository.
        </p>
      </GuideSection>

      <GuideSection title="/impact <file path>" example="/impact src/index.ts">
        <p>
          Finds the files that import or reference the file you name, directly or through other files.
          Dependents include files that import it directly and files that import those files.
        </p>
        <p>
          <span className="text-ink">Output:</span> a scope note, the dependent files, and a short
          explanation. If nothing imports the file, the reply says no files depend on
          it.
        </p>
        <ImpactSupport />
        <p>
          Type the path from the repository root, exactly as it appears, including capital letters. Example:
          tests/test_login.py.
        </p>
      </GuideSection>

      <p className="text-xs text-ink-3">
        Questions are limited to 1,000 characters. Answers come only from this repository. Type /help in the
        console for the command list.
      </p>
    </div>
  );
}
