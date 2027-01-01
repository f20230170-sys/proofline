export type Delivery = {
  group: string;
  reader?: "local" | "groq";
  busy?: boolean;
  files?: File[];
  error?: string;
  results?: {
    index: number;
    file: string;
    receipt: "ACCEPTED" | "REUSED" | "INVALID" | "CONFLICT";
    id?: string;
    error?: string;
  }[];
};
