import type { Metadata } from "next";
import { SkillLibrary } from "@/components/marketing/skill-library";
import { ClosingCta, Container, PageHero } from "@/components/marketing/sections";

export const metadata: Metadata = {
  title: "Research Skills",
  description:
    "The 34 research skills in NexScholar, from topic discovery to the viva, with an example request for each.",
};

export default function Page() {
  return (
    <>
      <PageHero
        title="34 research skills"
        intro="Each skill is a tested way of doing one kind of research work, with its own steps, tools and checks. The assistant can choose them for you."
      />
      <Container className="py-12 md:py-16">
        <SkillLibrary />
      </Container>
      <ClosingCta />
    </>
  );
}
