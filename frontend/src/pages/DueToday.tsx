import { useState } from 'react';
import { Link } from 'react-router-dom';
import DueList from '../components/DueList';
import { messages } from '../i18n/en';

function localIsoDate(): string {
  const now = new Date();
  const year = now.getFullYear();
  const month = String(now.getMonth() + 1).padStart(2, '0');
  const day = String(now.getDate()).padStart(2, '0');
  return `${year}-${month}-${day}`;
}

function DueToday() {
  const [selectedDate, setSelectedDate] = useState(localIsoDate);

  return (
    <main className="page-shell">
      <section className="card page-header" aria-labelledby="due-today-title">
        <div>
          <p className="eyebrow">Home Assistant</p>
          <h1 id="due-today-title">{messages.dueTodayTitle}</h1>
        </div>
        <div className="page-header__actions">
          <label className="input-group" htmlFor="date-picker">
            <span>{messages.dueDateLabel}</span>
            <input
              id="date-picker"
              type="date"
              value={selectedDate}
              onChange={(event) => setSelectedDate(event.target.value)}
            />
          </label>
          <Link className="secondary-button" to="/tasks">
            {messages.allTasks}
          </Link>
          <Link className="primary-button" to="/create">
            {messages.createTask}
          </Link>
        </div>
      </section>
      <DueList queryDate={selectedDate} />
    </main>
  );
}

export default DueToday;
