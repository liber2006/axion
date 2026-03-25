/**
 * Markdown Blog Engine - TypeScript Implementation
 *
 * A complete blog engine with markdown rendering, tag management,
 * full-text search, comments, RSS feeds, and token-based auth.
 */

import { Store } from "./store";
import { AuthService } from "./auth";
import { PostService } from "./posts";
import { TagService } from "./tags";
import { SearchService } from "./search";
import { CommentService } from "./comments";
import { FeedService } from "./feed";

export class BlogEngine {
  readonly store: Store;
  readonly auth: AuthService;
  readonly posts: PostService;
  readonly tags: TagService;
  readonly search: SearchService;
  readonly comments: CommentService;
  readonly feed: FeedService;

  constructor(options?: {
    dataDir?: string;
    siteTitle?: string;
    siteUrl?: string;
    siteDescription?: string;
  }) {
    const { dataDir, siteTitle, siteUrl, siteDescription } = options ?? {};
    this.store = new Store(dataDir);
    this.auth = new AuthService(this.store);
    this.posts = new PostService(this.store);
    this.tags = new TagService(this.store);
    this.search = new SearchService(this.store);
    this.comments = new CommentService(this.store);
    this.feed = new FeedService(this.store, siteTitle, siteUrl, siteDescription);
  }
}

function main(): void {
  const engine = new BlogEngine();

  // Register and login
  const user = engine.auth.register("alice", "secret123", "Alice Johnson");
  const token = engine.auth.login("alice", "secret123");
  const currentUser = engine.auth.validateToken(token);
  console.log(`Logged in as: ${currentUser.displayName}`);

  // Create tags
  engine.tags.create("typescript", "TypeScript programming language");
  engine.tags.create("tutorial", "Step-by-step guides");
  engine.tags.create("web", "Web development");

  // Create posts
  const post1 = engine.posts.create(
    "Getting Started with TypeScript",
    "# Getting Started\n\nTypeScript is a **great** language.\n\n## Features\n\n- Type safety\n- Great tooling\n- JavaScript compatible\n\n```typescript\nconsole.log('Hello, World!');\n```\n\nVisit [typescriptlang.org](https://typescriptlang.org) for more.",
    user.id,
    ["typescript", "tutorial"],
    "published"
  );

  const post2 = engine.posts.create(
    "Web Development Basics",
    "# Web Dev\n\nLearn the *fundamentals* of web development.\n\n1. HTML\n2. CSS\n3. JavaScript",
    user.id,
    ["web", "tutorial"],
    "published"
  );

  const post3 = engine.posts.create(
    "My Draft Post",
    "This is not ready yet.",
    user.id,
    [],
    "draft"
  );

  console.log(`\nCreated post: ${post1.title} (slug: ${post1.slug})`);
  console.log(`HTML preview: ${post1.html.slice(0, 100)}...`);

  // Comments
  const comment = engine.comments.create(post1.id, user.id, "Great article!");
  const reply = engine.comments.create(post1.id, user.id, "Thanks!", comment.id);
  const tree = engine.comments.listForPost(post1.id);
  console.log(
    `\nComments on post: ${tree.length} top-level, ${tree[0].replies.length} replies`
  );

  // Search
  const results = engine.search.search("typescript");
  console.log(`\nSearch 'typescript': ${results.total} result(s)`);

  // Tag cloud
  const cloud = engine.tags.tagCloud();
  console.log(`\nTag cloud: ${cloud.map((t) => `${t.name}(${t.count})`).join(", ")}`);

  // Pagination
  const page = engine.posts.listPublished(1, 2);
  console.log(`\nPublished: ${page.total} posts, page ${page.page}/${page.totalPages}`);

  // Related posts
  const related = engine.posts.related(post1.id);
  console.log(`Related to '${post1.title}': ${related.map((p) => p.title).join(", ")}`);

  // Archive
  const archive = engine.posts.archive();
  console.log(`\nArchive: ${JSON.stringify(Object.keys(archive))}`);

  // RSS
  const rss = engine.feed.generate(10);
  console.log(`\nRSS feed length: ${rss.length} chars`);
  console.log(rss.slice(0, 200) + "...");

  // Drafts
  const drafts = engine.posts.listDrafts(user.id);
  console.log(`\nDrafts: ${drafts.items.map((d) => d.title).join(", ")}`);

  // Logout
  engine.auth.logout(token);
  console.log("\nLogged out successfully.");
}

main();
