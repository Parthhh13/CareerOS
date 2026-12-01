export interface NavItem {
  id: string;
  label: string;
  counts?: { value: number; label: string; tone?: "cyan" | "green" | "violet" | "amber" }[];
}

export const NAV_SECTIONS: NavItem[] = [
  {
    id: "jobs",
    label: "Jobs",
    counts: [
      { value: 0, label: "New", tone: "cyan" },
      { value: 0, label: "Strong", tone: "green" },
    ],
  },
  {
    id: "applications",
    label: "Applications",
    counts: [
      { value: 0, label: "Active", tone: "violet" },
      { value: 0, label: "Interviews", tone: "green" },
    ],
  },
  { id: "interviews", label: "Interviews", counts: [{ value: 0, label: "Upcoming", tone: "amber" }] },
  { id: "resume", label: "Resume", counts: [{ value: 0, label: "Versions", tone: "violet" }] },
  { id: "brain", label: "Career Brain" },
  { id: "jobsearch", label: "Job Search" },
  { id: "outreach", label: "Outreach" },
  { id: "interviewprep", label: "Interview Prep" },
];
