# GitHub queries

Part of [review-pr-oss](SKILL.md). Section numbers (`§N`) refer to that file.

## My review history (§1)
```bash
gh api graphql -f query='
query($owner:String!,$repo:String!,$number:Int!,$me:String!,$before:String) {
  repository(owner:$owner, name:$repo) {
    pullRequest(number:$number) {
      reviews(last:100, before:$before, author:$me, states:[COMMENTED,APPROVED,CHANGES_REQUESTED]) {
        pageInfo { hasPreviousPage startCursor }
        nodes { submittedAt body commit { oid } comments(first:1) { nodes { replyTo { id } } } }
      }
    }
  }
}' -f owner=<owner> -f repo=<repo> -F number=<number> -f me=<me>
```
While a page holds no counted review (§1) and `hasPreviousPage` is true, repeat with `-f before=<startCursor>`.

## Review threads (§5)
REST's `/comments` and `/reviews` don't expose `isResolved` or thread ids.
```bash
gh api graphql -f query='
query($owner:String!,$repo:String!,$number:Int!,$after:String) {
  repository(owner:$owner, name:$repo) {
    pullRequest(number:$number) {
      reviewThreads(first:100, after:$after) {
        pageInfo { hasNextPage endCursor }
        nodes {
          id isResolved isOutdated path line
          comments(first:50) { pageInfo { hasNextPage endCursor } nodes { id body author { login } } }
        }
      }
    }
  }
}' -f owner=<owner> -f repo=<repo> -F number=<number>
```
Paginate with `after` while `hasNextPage` is true. A thread whose `comments.pageInfo.hasNextPage` is true needs its
remaining comments, since the last ones carry the decision: page them with
`node(id:<thread id>) { ... on PullRequestReviewThread { comments(first:50, after:<endCursor>) { ... } } }`.

## Resolve a thread (§7)
```bash
gh api graphql -f query='mutation($id:ID!){resolveReviewThread(input:{threadId:$id}){thread{isResolved}}}' -f id=<threadId>
```
