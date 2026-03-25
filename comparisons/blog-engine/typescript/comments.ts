/**
 * Comment system module.
 * Supports CRUD operations and nested (threaded) replies.
 */

import { randomBytes } from "crypto";
import { Store } from "./store";
import { Comment, CommentTree, Post } from "./types";

export class CommentService {
  constructor(private store: Store) {}

  create(
    postId: string,
    authorId: string,
    body: string,
    parentId: string | null = null
  ): Comment {
    const post = this.store.get<Post>("posts", postId);
    if (!post) throw new Error(`Post '${postId}' not found`);

    if (parentId) {
      const parent = this.store.get<Comment>("comments", parentId);
      if (!parent) throw new Error(`Parent comment '${parentId}' not found`);
      if (parent.postId !== postId) {
        throw new Error("Parent comment belongs to a different post");
      }
    }

    const commentId = randomBytes(8).toString("hex");
    const now = new Date().toISOString();

    const comment: Comment = {
      id: commentId,
      postId,
      authorId,
      body,
      parentId,
      createdAt: now,
      updatedAt: now,
    };

    this.store.put("comments", commentId, comment);
    return comment;
  }

  get(commentId: string): Comment | undefined {
    return this.store.get<Comment>("comments", commentId);
  }

  update(commentId: string, body: string): Comment | undefined {
    const comment = this.store.get<Comment>("comments", commentId);
    if (!comment) return undefined;

    comment.body = body;
    comment.updatedAt = new Date().toISOString();
    this.store.put("comments", commentId, comment);
    return comment;
  }

  delete(commentId: string): boolean {
    const comment = this.store.get<Comment>("comments", commentId);
    if (!comment) return false;

    // Recursively delete children
    const children = this.store.query<Comment>(
      "comments",
      (c) => c.parentId === commentId
    );
    for (const child of children) {
      this.delete(child.id);
    }

    return this.store.delete("comments", commentId);
  }

  listForPost(postId: string): CommentTree[] {
    const allComments = this.store
      .query<Comment>("comments", (c) => c.postId === postId)
      .sort((a, b) => a.createdAt.localeCompare(b.createdAt));

    const byId = new Map<string, CommentTree>();
    for (const comment of allComments) {
      byId.set(comment.id, { ...comment, replies: [] });
    }

    const roots: CommentTree[] = [];
    for (const comment of allComments) {
      const node = byId.get(comment.id)!;
      if (comment.parentId && byId.has(comment.parentId)) {
        byId.get(comment.parentId)!.replies.push(node);
      } else {
        roots.push(node);
      }
    }

    return roots;
  }

  countForPost(postId: string): number {
    return this.store.query<Comment>("comments", (c) => c.postId === postId).length;
  }
}
