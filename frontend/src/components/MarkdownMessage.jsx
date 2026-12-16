import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";

function cleanContent(text) {
  if (!text) return "";
  return String(text).replace(/<think>[\s\S]*?<\/think>/g, "").trim();
}

export default function MarkdownMessage({ content }) {
  const cleaned = cleanContent(content);

  return (
    <div className="markdown-body">
      <ReactMarkdown
        remarkPlugins={[remarkGfm]}
        components={{
          table: ({ children }) => (
            <div className="table-scroll md-table-wrap">
              <table className="nexus-table md-table">{children}</table>
            </div>
          ),
          a: ({ href, children }) => (
            <a href={href} target="_blank" rel="noreferrer">
              {children}
            </a>
          ),
        }}
      >
        {cleaned}
      </ReactMarkdown>
    </div>
  );
}
