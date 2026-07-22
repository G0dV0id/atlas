import { BrowserRouter, Routes, Route } from "react-router-dom";
import { RepoListPage } from "@/pages/RepoListPage";
import { RepoDetailPage } from "@/pages/RepoDetailPage";

export default function App() {
  return (
    <BrowserRouter>
      <Routes>
        <Route path="/" element={<RepoListPage />} />
        <Route path="/repos/:repoId" element={<RepoDetailPage />} />
      </Routes>
    </BrowserRouter>
  );
}
