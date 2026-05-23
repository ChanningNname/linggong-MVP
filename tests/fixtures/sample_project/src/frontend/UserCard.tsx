import type { UserDTO } from "./types"
import React from "react"

export function UserCard(props: { user: UserDTO }) {
  return <div>{props.user.name}</div>
}

export const InlineCard = (props: { user: UserDTO }) => {
  return <span>{props.user.id}</span>
}

export function useUser(id: string) {
  return { id }
}
