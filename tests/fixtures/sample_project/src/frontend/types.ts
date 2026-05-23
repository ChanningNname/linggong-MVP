export interface EntityBase {
  id: string
}

export interface UserDTO extends EntityBase {
  id: string
  name?: string
}

export type UserPayload = {
  id: string
  name?: string
}

export type UserStatus = "active" | "disabled"

export enum ReviewStatus {
  Pending = "pending",
  Approved = "approved",
}
