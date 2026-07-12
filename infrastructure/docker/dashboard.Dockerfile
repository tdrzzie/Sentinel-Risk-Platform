FROM node:22-alpine

WORKDIR /app
COPY apps/dashboard/package.json /app/package.json
RUN npm install
COPY apps/dashboard /app

EXPOSE 5173
CMD ["npm", "run", "dev"]

