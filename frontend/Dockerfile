# --- Stage 1: сборка ---
FROM node:20-alpine AS build

WORKDIR /app

COPY package*.json ./
# Lock-файл не коммитится в репозиторий — используем npm install
# (он разрешит зависимости и сгенерирует package-lock.json на этапе сборки)
RUN npm install --no-audit --no-fund

COPY . .
RUN npm run build

# --- Stage 2: nginx ---
FROM nginx:alpine

COPY --from=build /app/dist /usr/share/nginx/html
COPY nginx.conf /etc/nginx/conf.d/default.conf

EXPOSE 80

CMD ["nginx", "-g", "daemon off;"]
