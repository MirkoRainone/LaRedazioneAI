import { fetchArticlesPage, fetchStatus } from "@/lib/api";
import { NewsHeader } from "@/components/NewsHeader";
import { HomeFeedClient } from "@/components/HomeFeedClient";

export const dynamic = "force-dynamic";

interface HomePageProps {
  searchParams?: { topic?: string };
}

export default async function HomePage({ searchParams }: HomePageProps) {
  const initialTopic = searchParams?.topic?.trim() || "";
  const [articlesResult, status] = await Promise.all([
    fetchArticlesPage({ limit: 12, offset: 0, topic: initialTopic }),
    fetchStatus(),
  ]);

  return (
    <div className="flex flex-1 flex-col bg-paper">
      <NewsHeader status={status} />
      <HomeFeedClient
        initialArticles={articlesResult.articles}
        initialTotal={articlesResult.total}
        initialStatus={status}
        initialOffline={articlesResult.offline}
        initialTopic={initialTopic}
      />
    </div>
  );
}
