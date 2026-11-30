import {createRoot} from 'react-dom/client';
import App from './App';
import {loadPolicy} from './policy';
loadPolicy().finally(() => createRoot(document.getElementById('root')!).render(<App/>));
