// What a reader can improve. A new skill is one new entry here.
import type { MessageKey } from "../messages";

export const skills = [
  { value: "vocabulary", label: "skillVocabulary" },
  { value: "comprehension", label: "skillComprehension" },
  { value: "reading_speed", label: "skillReadingSpeed" },
] as const satisfies readonly { readonly value: string; readonly label: MessageKey }[];

export type Skill = (typeof skills)[number]["value"];

export function isSkill(value: unknown): value is Skill {
  return skills.some((skill) => skill.value === value);
}

/** The known skills among the values, each once, in the order of the list. */
export function skillsOf(values: readonly unknown[]): readonly Skill[] {
  return skills.map((skill) => skill.value).filter((skill) => values.includes(skill));
}
