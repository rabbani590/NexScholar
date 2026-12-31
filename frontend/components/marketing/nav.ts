export const productLinks = [
  { href: "/features", label: "All features", line: "The whole workspace on one page" },
  { href: "/ai-assistant", label: "AI Research Assistant", line: "Ask in your own words and see which skills answer" },
  { href: "/literature-review", label: "Literature Review", line: "Search, check, compare and find gaps" },
  { href: "/research-methodology", label: "Research Methodology", line: "Designs that fit the question and the field" },
  { href: "/statistical-analysis", label: "Statistical Analysis", line: "Computed results with their assumptions" },
  { href: "/thesis-workspace", label: "Thesis Workspace", line: "Eight sections, one connected argument" },
];

export const mainLinks = [
  { href: "/research-skills", label: "Skills" },
  { href: "/research-disciplines", label: "Disciplines" },
  { href: "/for-universities", label: "Universities" },
  { href: "/pricing", label: "Pricing" },
];

export const footerGroups = [
  { title: "Product", links: productLinks.map(({ href, label }) => ({ href, label })) },
  {
    title: "Explore",
    links: [
      { href: "/research-skills", label: "Research skills" },
      { href: "/research-disciplines", label: "Research disciplines" },
      { href: "/for-universities", label: "For universities" },
      { href: "/pricing", label: "Pricing" },
    ],
  },
  {
    title: "Company",
    links: [
      { href: "/about", label: "About NexScholar" },
      { href: "/faq", label: "FAQ" },
      { href: "/contact", label: "Contact" },
      { href: "/privacy", label: "Privacy Policy" },
      { href: "/terms", label: "Terms and Conditions" },
    ],
  },
];
