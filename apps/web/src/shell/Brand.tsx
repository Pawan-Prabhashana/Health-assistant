import mark from '../assets/mark.png';
import styles from './Brand.module.css';

export function Brand() {
  return (
    <span className={styles.brand}>
      <img src={mark} alt="" width={36} height={36} />
      <span>Sahana</span>
      <span lang="si" className={styles.sinhala}>
        සහන
      </span>
    </span>
  );
}
