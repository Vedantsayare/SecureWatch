import type { User } from "@/lib/types";

export const PASSWORD_HINT = "At least 10 characters with upper and lower case, a digit and a symbol.";

export const isLocked = (user: User) => user.locked_until !== null && Date.parse(user.locked_until) > Date.now();
