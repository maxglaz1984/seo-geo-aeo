# --- Stage 1: сборка ---
FROM node:20-alpine AS build

WORKDIR /app

COPY package*.json ./
# npm ci требует package-lock.json; при его отсутствии выполняется npm install
RUN npm ci --no-audit --no-fund || npm install --no-audit --no-fund

COPY . .
RUN npm run build

# --- Stage 2: nginx ---
FROM nginx:alpine

COPY --from=build /app/dist /usr/share/nginx/html
COPY nginx.conf /etc/nginx/conf.d/default.conf

EXPOSE 80

CMD ["nginx", "-g", "daemon off;"]
