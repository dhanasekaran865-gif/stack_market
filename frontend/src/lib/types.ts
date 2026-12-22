export interface UserInfo {
  id: number;
  role?: string;
  team_code?: string;
  team_name?: string;
  username?: string;
  email?: string;
  full_name?: string;
  assigned_group_id?: number | null;
  assigned_group_code?: string | null;
  assigned_group_name?: string | null;
  group_id?: number;
  group_code?: string;
  group_name?: string;
  wallet_balance?: number;
  starting_budget?: number;
}

export interface CategoryInfo {
  id: number;
  code: string;
  name: string;
  description: string;
  sequence_number: number;
  base_price: number;
}

export interface AuctionBidRecord {
  id: number;
  team_id: number;
  team_code: string;
  team_name: string;
  bid_amount: number;
  status: string;
  created_at: string;
}

export interface AuctionState {
  id: number;
  group_id: number;
  group_code: string;
  group_name: string;
  category_id: number;
  category_code: string;
  category_name: string;
  category_sequence: number;
  product_id: number;
  product_name: string;
  product_description: string;
  slot_number: number;
  total_slots: number;
  sold_slots: number;
  slots_remaining: number;
  status: "pending" | "live" | "paused" | "closed" | "cancelled";
  base_price: number;
  min_increment: number;
  current_highest_bid: number | null;
  highest_bidder_team_id: number | null;
  highest_bidder_team_code: string | null;
  highest_bidder_team_name: string | null;
  min_next_bid: number;
  anti_snipe_enabled: boolean;
  anti_snipe_window_seconds: number;
  anti_snipe_extend_seconds: number;
  extension_count: number;
  starts_at: string | null;
  ends_at: string | null;
  closed_at: string | null;
  seconds_remaining: number;
  server_now: string;
  recent_bids: AuctionBidRecord[];
}

export interface GroupSnapshot {
  id: number;
  group_code: string;
  group_name: string;
  status: "idle" | "live" | "paused" | "awaiting_allocation" | "completed";
  connected_teams: number;
  total_teams: number;
  completed_categories_count: number;
  total_categories: number;
  current_category: CategoryInfo | null;
  category_slots: {
    total_slots: number;
    sold_slots: number;
    remaining_slots: number;
    total_teams: number;
    teams_remaining: number;
  };
  teams_yet_to_purchase: number;
  unpurchased_teams: {
    id: number;
    team_code: string;
    team_name: string;
    wallet_balance: number;
  }[];
  total_spent: number;
  active_auction: AuctionState | null;
  last_auction: AuctionState | null;
  category_products: {
    id: number;
    product_name: string;
    description: string;
    base_price: number;
    available_slots: number;
    sold_slots: number;
    remaining_slots: number;
  }[];
  started_at: string | null;
  completed_at: string | null;
  server_now: string;
}

export interface NotificationItem {
  id: number;
  category: string;
  title: string;
  message: string;
  severity: "info" | "success" | "warning" | "error";
  is_read: boolean;
  created_at: string;
}

export interface StackSlot {
  category_id: number;
  code: string;
  name: string;
  sequence_number: number;
  base_price: number;
  status: "purchased" | "current" | "upcoming";
  purchase: {
    id: number;
    product_id: number;
    product_name: string;
    product_description: string;
    winning_amount: number;
    allocation_type: string;
    created_at: string;
  } | null;
}

export interface TeamDashboardData {
  team: {
    id: number;
    team_code: string;
    team_name: string;
    group_id: number;
    group_code: string;
    group_name: string;
    wallet_balance: number;
    starting_budget: number;
    total_spent: number;
    purchased_count: number;
    total_categories: number;
    has_purchased_current_category: boolean;
  };
  group: GroupSnapshot;
  stack_slots: StackSlot[];
  current_bids: {
    id: number;
    auction_id: number;
    product_name: string;
    bid_amount: number;
    status: string;
    created_at: string;
  }[];
  notifications: NotificationItem[];
}
