/**
 * Shared type definitions for the blog engine.
 */

export interface Post {
  id: string;
  title: string;
  slug: string;
  body: string;
  html: string;
  authorId: string;
  tags: string[];
  status: "draft" | "published";
  createdAt: string;
  updatedAt: string;
}

export interface Tag {
  id: string;
  name: string;
  slug: string;
  description: string;
  createdAt: string;
}

export interface TagCloudEntry extends Tag {
  count: number;
}

export interface Comment {
  id: string;
  postId: string;
  authorId: string;
  body: string;
  parentId: string | null;
  createdAt: string;
  updatedAt: string;
}

export interface CommentTree extends Comment {
  replies: CommentTree[];
}

export interface User {
  id: string;
  username: string;
  passwordHash: string;
  salt: string;
  displayName: string;
  createdAt: string;
}

export interface UserInfo {
  id: string;
  username: string;
  displayName: string;
}

export interface AuthToken {
  token: string;
  userId: string;
  expiresAt: number;
}

export interface PaginatedResult<T> {
  items: T[];
  page: number;
  perPage: number;
  total: number;
  totalPages: number;
}

export interface PostUpdate {
  title?: string;
  body?: string;
  tags?: string[];
  status?: "draft" | "published";
}

export interface Archive {
  [year: string]: {
    [month: string]: Post[];
  };
}
