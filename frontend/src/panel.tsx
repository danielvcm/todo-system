import React from 'react';
import { createRoot, Root } from 'react-dom/client';
import { MemoryRouter } from 'react-router-dom';
import App from './App';
import { setHomeAssistant, type HomeAssistantLike } from './services/haConnector';
import styles from './styles/ha-theme.css?inline';

class TodoSystemPanel extends HTMLElement {
  private root?: Root;
  private hassValue?: HomeAssistantLike;

  set hass(hass: HomeAssistantLike) {
    this.hassValue = hass;
    setHomeAssistant(hass);
  }

  connectedCallback(): void {
    setHomeAssistant(this.hassValue);
    if (this.root) {
      return;
    }

    const shadowRoot = this.shadowRoot ?? this.attachShadow({ mode: 'open' });
    const style = document.createElement('style');
    style.textContent = styles;
    const app = document.createElement('div');
    app.className = 'todo-system-panel';
    shadowRoot.replaceChildren(style, app);

    this.root = createRoot(app);
    this.root.render(
      <React.StrictMode>
        <MemoryRouter>
          <App />
        </MemoryRouter>
      </React.StrictMode>
    );
  }

  disconnectedCallback(): void {
    this.root?.unmount();
    this.root = undefined;
    setHomeAssistant(undefined);
  }
}

if (!customElements.get('todo-system-panel')) {
  customElements.define('todo-system-panel', TodoSystemPanel);
}
