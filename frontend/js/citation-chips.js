const evidenceIdPattern = /^(?=.*[A-Za-z])(?=.*\d)(?=.*-)[A-Za-z0-9._-]+$/;
const trailingPunctuationPattern = /[.,!?):]+$/;

function pushText(parts, text) {
  if (!text) {
    return;
  }
  const previous = parts[parts.length - 1];
  if (previous?.kind === "text") {
    previous.text += text;
  } else {
    parts.push({ kind: "text", text });
  }
}

function evidenceCandidate(token, knownIds) {
  if (knownIds.has(token)) {
    return { id: token, punctuation: "" };
  }
  const id = token.replace(trailingPunctuationPattern, "");
  return id !== token && evidenceIdPattern.test(id)
    ? { id, punctuation: token.slice(id.length) }
    : evidenceIdPattern.test(token)
      ? { id: token, punctuation: "" }
      : null;
}

export function splitCitations(answer, evidenceIds = []) {
  const text = typeof answer === "string" ? answer : "";
  const knownIds = new Set(evidenceIds);
  const parts = [];
  const bracketPattern = /\[([^\[\]]*)\]/g;
  let lastIndex = 0;
  let match;

  while ((match = bracketPattern.exec(text)) !== null) {
    pushText(parts, text.slice(lastIndex, match.index));
    const bracketContent = match[1];
    const tokens = bracketContent.split(/([,;\s]+)/);
    const recognized = tokens.some((token) => (
      token && !/^[,;\s]+$/.test(token) && evidenceCandidate(token, knownIds)
    ));

    if (!recognized) {
      pushText(parts, match[0]);
      lastIndex = bracketPattern.lastIndex;
      continue;
    }

    pushText(parts, "[");
    for (const token of tokens) {
      if (!token) {
        continue;
      }
      if (/^[,;\s]+$/.test(token)) {
        pushText(parts, token);
        continue;
      }

      const candidate = evidenceCandidate(token, knownIds);
      if (candidate) {
        parts.push({
          kind: "citation",
          id: candidate.id,
          found: knownIds.has(candidate.id),
        });
        pushText(parts, candidate.punctuation);
      } else {
        pushText(parts, token);
      }
    }
    pushText(parts, "]");
    lastIndex = bracketPattern.lastIndex;
  }

  pushText(parts, text.slice(lastIndex));
  return parts;
}
