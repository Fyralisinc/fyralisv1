// Change the reading rhythm, never the saved facts or their order.
// Sentence segmentation keeps version numbers, punctuation and qualifications intact.
export function GoalReadingPoints({
  text,
  className,
  id,
}: {
  text: string;
  className?: string;
  id?: string;
}) {
  const points = [
    ...new Intl.Segmenter(undefined, { granularity: "sentence" }).segment(text),
  ]
    .map((item) => item.segment.trim())
    .filter(Boolean);
  return (
    <div
      className={`goal-reading-points ${className ?? ""}`}
      id={id}
      data-ask-passage
    >
      {points.length > 1 ? (
        <ul>
          {points.map((point, index) => (
            <li key={index}>{point} </li>
          ))}
        </ul>
      ) : (
        <p>{text}</p>
      )}
    </div>
  );
}
