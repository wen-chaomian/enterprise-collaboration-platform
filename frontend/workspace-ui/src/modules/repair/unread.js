// Card unread totals use the same communication-message count as the list.
export function repairUnreadCount(order) {
  const messages = Math.max(0, Number(order.unreadMessageCount) || 0)
  return messages
}
