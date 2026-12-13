import {defineConfig} from '@playwright/test';
export default defineConfig({testDir:'./tests',fullyParallel:true,timeout:30000,use:{baseURL:'http://127.0.0.1:5173',channel:process.env.TEST_BROWSER_CHANNEL||undefined,trace:'retain-on-failure'},webServer:{command:'npm run dev',url:'http://127.0.0.1:5173',reuseExistingServer:!process.env.CI},reporter:'list'});
