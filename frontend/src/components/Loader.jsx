export default function Loader({ text = 'Загрузка данных…' }) {
  return (
    <div className="loader">
      <div className="spinner" />
      <span>{text}</span>
    </div>
  );
}
