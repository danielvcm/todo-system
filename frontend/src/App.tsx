import { Navigate, Route, Routes } from 'react-router-dom';
import DueToday from './pages/DueToday';
import CreateTask from './pages/CreateTask';
import TaskList from './pages/TaskList';
import TaskDetail from './pages/TaskDetail';

function App() {
  return (
    <div className="app-shell">
      <Routes>
        <Route path="/" element={<DueToday />} />
        <Route path="/create" element={<CreateTask />} />
        <Route path="/tasks" element={<TaskList />} />
        <Route path="/tasks/:taskId" element={<TaskDetail />} />
        <Route path="*" element={<Navigate to="/" replace />} />
      </Routes>
    </div>
  );
}

export default App;
